"""Precios reales de IOL en el formato que ya usa Broker (decisión 135).

Broker toma la cotización de cada empresa una vez por minuto y la guarda. Con eso arma las barras de 5 minutos: la barra de las
11:05 es la última cotización conocida a esa hora, con un minuto de tolerancia porque la consulta tarda. Una barra sin
cotización (Broker apagado, IOL caído) queda marcada como faltante: las técnicas no la ven y ninguna orden se ejecuta en ella.

El calendario sale de IOL: si ninguna cotización es de hoy, no hay rueda. Importes en centavos."""

from bisect import bisect_right
from datetime import date, datetime, timedelta
from functools import partial
from itertools import pairwise
from math import sqrt
from statistics import median
from threading import Lock
from weakref import WeakKeyDictionary
from zoneinfo import ZoneInfo

import sqlalchemy as sa

from .. import listas, settings, velas
from ..intermediario import simulado
from ..scenario import indicators
from ..simulation_inputs import (
    APERTURA,
    BARRAS_POR_RUEDA,
    CIERRE,
    indice_barra,
    minutos,
)
from ..store import (
    connect_insert,
    imported_days,
    iol_accounts,
    market_daily,
    market_ticks,
    market_trades,
    watchlist,
)
from . import cierre
from .cliente import IolError

ZONA = ZoneInfo("America/Argentina/Buenos_Aires")
TOLERANCIA = 60  # segundos después de la barra en que una cotización todavía cuenta para ella
DESDE, HASTA = APERTURA * 60, CIERRE * 60
RUEDAS = 249  # las mismas que el escenario simulado: un año
ANIOS = 5  # historia diaria que se pide y se guarda; lo anterior al último año solo lo usan la tendencia semanal y la mensual (dec. 179)
MARGEN_VIVO = 5  # segundos: lo que tarda en guardarse una operación recibida en vivo; las más nuevas entran en la cotización siguiente
SALTO_DUDOSO = 0.35  # ESTIMADO: un cambio mayor entre dos cierres parece un split sin ajustar, no un movimiento
SUBA_DUDOSA = 0.8  # ESTIMADO: hacia arriba, un contrasplit es de 2 a 1 o más. El 21/11/2023 hubo subas reales del 40 % (decisión 179)
# Cambios de cantidad de acciones o de ratio del CEDEAR comprobados con una fuente: (día, papeles nuevos por cada uno viejo). No se deducen
# de una caída del precio (docs/fichas/noticias.md): se agregan a mano, con su fuente en docs/decisiones.md (decisiones 177 y 179)
SPLITS = {"YPFD": [("2026-08-03", 10)], "AAPL": [("2024-01-24", 2)], "NVDA": [("2024-06-10", 10)], "AVGO": [("2024-07-15", 10)],
          "MSFT": [("2022-11-17", 3)], "FCX": [("2022-11-17", 3)], "TSM": [("2022-11-17", 27)]}
CERCA_DEL_SPLIT = 7  # días: el precio nuevo puede aparecer algún día antes o después del anunciado


def _centavos(x):
    if isinstance(x, bool) or not isinstance(x, (int, float)) or not x > 0:
        return None
    return round(x * 100)


def momento(texto):
    """Fecha de IOL en hora argentina. Puede venir con zona o sin ella (se toma como argentina); None si no se entiende."""
    try:
        t = datetime.fromisoformat(str(texto).strip())
    except ValueError:
        return None
    return t.astimezone(ZONA) if t.tzinfo else t.replace(tzinfo=ZONA)


def segundo(now):
    return now.hour * 3600 + now.minute * 60 + now.second


def tick(cotizacion, now):
    """La cotización como fila a guardar, o None si no es de una rueda de hoy (feriado, todavía sin operaciones)."""
    precios, volumen = cotizacion.get("prices") or {}, (cotizacion.get("volume") or {}).get("shares")
    precio, actualizada = _centavos(precios.get("current")), momento(cotizacion.get("last_updated"))
    if actualizada is None:  # sin fecha no se puede saber si hay rueda: no se confunde con un feriado
        raise IolError("RESPUESTA", "IOL devolvió una cotización sin fecha.")
    if precio is None or actualizada.date() != now.date() or not isinstance(volumen, (int, float)) or volumen <= 0:
        return None
    return {"day": now.date().isoformat(), "second": segundo(now), "price": precio, "volume": int(volumen),
            "open_price": _centavos(precios.get("open")),
            "high_price": _centavos(precios.get("high")), "low_price": _centavos(precios.get("low"))}


def _insertar(c, tabla, filas):
    c.execute(connect_insert(c)(tabla).on_conflict_do_nothing(), filas)


def _operado(c, simbolo, dia, segundo_):
    """Las operaciones recibidas en vivo desde la última cotización guardada hasta esta, en orden (decisión 174)."""
    t, o = market_ticks.c, market_trades.c
    previa = c.scalar(sa.select(sa.func.max(t.second)).where(t.symbol == simbolo, t.day == dia, t.second < segundo_)) or 0
    return c.execute(sa.select(o.second, o.price, o.volume).where(
        o.symbol == simbolo, o.day == dia, o.second > previa - MARGEN_VIVO, o.second <= segundo_ - MARGEN_VIVO).order_by(o.volume)).all()


def _extremos(operado, precio):
    """[[segundo, precio]] del mínimo y del máximo de esas operaciones, en el orden en que ocurrieron. Un precio que no se parece al de
    la cotización (otra unidad, un dato roto) no se usa."""
    validas = [x for x in operado if abs(x.price / precio - 1) <= SALTO_DUDOSO]
    if not validas:
        return None
    puntos = {(x.second, x.volume, x.price) for x in (min(validas, key=lambda x: x.price), max(validas, key=lambda x: x.price))}
    return [[s, p] for s, _, p in sorted(puntos)]


def guardar(c, simbolo, fila):
    if fila:
        _insertar(c, market_ticks, [{**fila, "path": _extremos(_operado(c, simbolo, fila["day"], fila["second"]), fila["price"]), "symbol": simbolo}])


def guardar_de_lo_operado(c, simbolo, now):
    """Si la consulta por minuto falló pero la transmisión en vivo sigue, la cotización es la última operación (decisión 174)."""
    dia, t = now.date().isoformat(), market_ticks.c
    operado = _operado(c, simbolo, dia, segundo(now))
    if operado:
        # el volumen sigue siendo el de la consulta: no está confirmado que los dos servicios midan lo mismo
        volumen = c.scalar(sa.select(sa.func.max(t.volume)).where(t.symbol == simbolo, t.day == dia))
        guardar(c, simbolo, {"day": dia, "second": segundo(now), "price": operado[-1].price, "volume": operado[-1].volume if volumen is None else volumen,
                             "open_price": None, "high_price": None, "low_price": None})


def _pasar_a_acciones_de_hoy(serie, splits):
    """Los cierres anteriores a cada split comprobado, divididos por su factor (docs/fichas/ADI.md). Se aplica donde el precio cae en esa
    proporción, cerca del día anunciado. Si IOL ya los trae ajustados no hay caída, y no se tocan."""
    for dia, factor in splits:
        cerca = [i for i in range(1, len(serie)) if abs((date.fromisoformat(serie[i][0]) - date.fromisoformat(dia)).days) <= CERCA_DEL_SPLIT
                 and _salto(serie[i - 1][1], serie[i][1]) and abs(serie[i][1] * factor / serie[i - 1][1] - 1) <= SALTO_DUDOSO]
        if cerca:
            serie = [(d, round(p / factor), v) for d, p, v in serie[:cerca[0]]] + serie[cerca[0]:]
    return serie


def _salto(antes, despues):
    cambio = despues / antes - 1
    return cambio < -SALTO_DUDOSO or cambio > SUBA_DUDOSA


def _sin_precios_sueltos(serie):
    """Sin los días cuyo precio salta y al siguiente vuelve adonde estaba: es un dato roto, no un cambio de cantidad de acciones."""
    return [x for i, x in enumerate(serie) if not (0 < i < len(serie) - 1 and _salto(serie[i - 1][1], x[1])
                                                   and abs(serie[i + 1][1] / serie[i - 1][1] - 1) <= SALTO_DUDOSO)]


def cierres(barras, hoy, simbolo=None):
    """[(día, cierre, volumen)] de las ruedas anteriores a hoy, con los splits comprobados ya ajustados. Si queda un salto que parece
    un split, se descarta lo anterior: las bases piden no usar una serie que no se pudo verificar."""
    por_dia = {}
    for b in barras:
        cierre, t = _centavos(b.get("close")), _dia_de(b)
        if cierre is None or t is None or t.date() >= hoy:
            continue
        previa = por_dia.get(t.date())
        if previa is None or t >= previa[0]:
            por_dia[t.date()] = (t, cierre, int(b.get("volume") or 0))
    serie = [(d.isoformat(), x[1], x[2]) for d, x in sorted(por_dia.items())]
    serie = _pasar_a_acciones_de_hoy(_sin_precios_sueltos(serie), SPLITS.get(simbolo, ()))
    corte = max((i for i in range(1, len(serie)) if _salto(serie[i - 1][1], serie[i][1])), default=0)
    return serie[corte:], serie[corte][0] if corte else None


ALCANCE_DEL_DIA = 0.15  # ESTIMADO: cuánto puede alejarse el mínimo o el máximo del día de su apertura y su cierre; más allá es un dato roto


def extremos(barra_diaria, cierre_):
    """(mínimo, máximo) de ese día en la misma escala que `cierre_`, que ya tiene ajustados los cambios de cantidad de acciones
    (decisión 285). (None, None) si no vienen."""
    abre, bajo, alto, cierra = (_centavos(barra_diaria.get(k)) for k in ("open", "low", "high", "close"))
    if not bajo or not alto or not cierra:
        return None, None
    abre = abre or cierra
    bajo, alto = max(min(bajo, abre, cierra), (1 - ALCANCE_DEL_DIA) * min(abre, cierra)), min(max(alto, abre, cierra), (1 + ALCANCE_DEL_DIA) * max(abre, cierra))
    return round(bajo * cierre_ / cierra), round(alto * cierre_ / cierra)


def _dia_de(b):
    sello = b.get("timestamp")
    return datetime.fromtimestamp(sello, ZONA) if isinstance(sello, (int, float)) and sello > 0 else momento(b.get("datetime"))


def falta_historia(c, simbolos, hoy):
    listos = set(c.scalars(sa.select(market_daily.c.symbol).where(market_daily.c.fetched == hoy.isoformat()).distinct()))
    return [s for s in simbolos if s not in listos]


def guardar_historia(c, simbolo, barras, hoy):
    """Reemplaza la historia de la empresa. Devuelve el día desde el que vale si hubo que descartar lo anterior."""
    serie, desde = cierres(barras, hoy, simbolo)
    if not serie:
        raise IolError("RESPUESTA", f"IOL no devolvió la historia de {simbolo}.")
    c.execute(market_daily.delete().where(market_daily.c.symbol == simbolo))
    validas = [(t, b) for b in barras if (t := _dia_de(b)) and _centavos(b.get("close"))]
    de_cada_dia = {t.date().isoformat(): b for t, b in sorted(validas, key=lambda x: x[0])}  # la última de cada día, la misma de la que sale el cierre
    c.execute(market_daily.insert(), [{"symbol": simbolo, "day": d, "close": p, "volume": v, "fetched": hoy.isoformat(),
                                       **dict(zip(("low", "high"), extremos(de_cada_dia[d], p), strict=True))} for d, p, v in serie])
    return desde


def barras(c, simbolo, stamp):
    """(precios, volúmenes, acumulados, faltantes, al_dia) de la rueda hasta el corte, sin mirar nada posterior a él.

    IOL informa lo operado en el día. Después de un hueco (Broker apagado) la barra siguiente recibiría de golpe el volumen de todo el
    hueco: se le deja solo su parte (decisión 144) y el total del día queda en `acumulados`."""
    return barras_de(cotizaciones(c, simbolo, stamp), stamp)


def cotizaciones(c, simbolo, stamp, tope=None):
    """Las guardadas de esa empresa en la rueda, hasta el corte o hasta el segundo `tope`."""
    return c.execute(sa.select(market_ticks).where(
        market_ticks.c.symbol == simbolo, market_ticks.c.day == stamp[:10],
        market_ticks.c.second <= (hasta_segundo(stamp) if tope is None else tope)).order_by(market_ticks.c.second)).mappings().all()


def barra(segundo_):
    """La barra de 5 minutos en la que cuenta esa cotización, igual que en `barras_de`. Sirve también para una columna."""
    return (segundo_ - TOLERANCIA - DESDE + 299) // 300


CAMPOS = ("second", "price", "volume", "open_price", "high_price", "low_price", "path")  # de una cotización guardada como lista


def como_filas(ticks):
    return [dict(zip(CAMPOS, [*x, None][:len(CAMPOS)])) for x in ticks]


def importadas(c, simbolo, dia):
    """Las cotizaciones de ese día traídas de Yahoo (decisión 195), marcadas con `yahoo`. Sin ellas, una lista vacía."""
    i, leidas = imported_days.c, _IMPORTADAS.setdefault(c.engine, {})
    version = c.execute(sa.select(i.fetched_at, i.step, i.bars).where(i.symbol == simbolo, i.day == dia)).first()
    if version is None:
        return []
    clave = simbolo, dia, *version
    filas = leidas.get(clave)
    if filas is None:
        filas = [f | {"yahoo": True} for f in como_filas(c.scalar(sa.select(i.ticks).where(i.symbol == simbolo, i.day == dia)) or ())]
        _recordar(leidas, clave, filas, 60)
    return list(filas)


def guardadas(c, simbolo, dia):
    """Las cotizaciones de una rueda pasada: las que Broker tomó de IOL y, en los tramos en que no tomó ninguna, las de Yahoo."""
    return completar(cotizaciones(c, simbolo, f"{dia} 23:59"), importadas(c, simbolo, dia))


def completar(propias, traidas):
    """Lo grabado con IOL más las barras de 5 minutos que le faltan y Yahoo tiene (decisión 268). Los precios de IOL no se cambian.

    El volumen es el acumulado del día y los dos no coinciden: Yahoo cuenta acciones e IOL, casi siempre, operaciones (#101). En cada
    hueco se suma entero lo que Yahoo vio operar en él (decisión 278) y lo de IOL sigue desde ahí con lo que fue sumando. Lo que IOL
    informa al volver incluye todo el hueco: se toma solo la parte de su barra, como en `barras_de`."""
    if not propias or not traidas:
        return list(propias or traidas)
    if abs(_cerca(traidas, propias[-1]["second"]) / propias[-1]["price"] - 1) > SALTO_DUDOSO:
        return list(propias)  # otra escala: un cambio de cantidad de acciones
    tengo = {barra(f["second"]) for f in propias}
    nuevas = [f for f in traidas if barra(f["second"]) not in tengo]
    salida, previa, i, total = [], None, 0, 0  # `previa`: la última de IOL, como vino; `total`: lo acumulado en lo que se devuelve
    acumulado = {f["second"]: a["volume"] for a, f in pairwise([traidas[0], *traidas])}  # lo que Yahoo llevaba justo antes
    base = hueco = 0  # lo que llevaban Yahoo y la salida al empezar el hueco
    for f in [*propias, None]:
        while i < len(nuevas) and (f is None or nuevas[i]["second"] < f["second"]):
            n = nuevas[i]
            if not salida or not salida[-1].get("yahoo"):  # empieza un hueco
                base, hueco = acumulado[n["second"]], total
            total = max(total, hueco + n["volume"] - base)
            salida.append(n | {"volume": total})
            i += 1
        if f is not None:
            sumo = max(0, f["volume"] - (previa["volume"] if previa else 0))
            if salida and salida[-1].get("yahoo"):
                sumo = round(sumo / max(1, barra(f["second"]) - (barra(previa["second"]) if previa else -1)))
            total += sumo
            salida.append(f if f["volume"] == total else {**f, "volume": total})
            previa = f
    return salida


def _cerca(filas, segundo_):
    return min(filas, key=lambda f: abs(f["second"] - segundo_))["price"]


def hasta_segundo(stamp):
    """El último segundo que se conoce en ese corte."""
    return (APERTURA + 5 * indice_barra(stamp)) * 60 + TOLERANCIA


def barras_de(filas, stamp):
    """`barras`, con las cotizaciones hasta el corte ya leídas."""
    ultima = indice_barra(stamp)
    if not filas:
        return [], [], [], [], False
    precios, volumenes, acumulados, faltan, i, acumulado, ultimo = [], [], [], [], 0, 0, None
    for k in range(ultima + 1):
        limite = (APERTURA + 5 * k) * 60 + TOLERANCIA
        nueva = None
        while i < len(filas) and filas[i]["second"] <= limite:
            nueva = filas[i]
            i += 1
        if nueva:
            precios.append(nueva["price"])
            hueco = next((n for n in range(k) if k - 1 - n not in faltan), k)  # barras seguidas sin dato antes de esta
            volumenes.append(round(max(0, nueva["volume"] - acumulado) / (hueco + 1)))
            acumulado, ultimo = max(acumulado, nueva["volume"]), nueva["price"]
        elif k == 0 and filas[0]["open_price"]:  # Broker arrancó tarde: el precio de apertura lo informa IOL
            ultimo = filas[0]["open_price"]
            precios.append(ultimo)
            volumenes.append(0)
        else:
            precios.append(ultimo if ultimo is not None else filas[0]["price"])
            volumenes.append(0)
            faltan.append(k)
        acumulados.append(acumulado)
    return precios, volumenes, acumulados, faltan, not faltan or faltan[-1] != ultima


def recorrido(c, simbolo, stamp):
    """(curva, mínimos, máximos) hasta el corte (decisión 139). `curva`: [[posición en barras, precio]] con cada cotización guardada
    y con el mínimo o el máximo nuevo que IOL informa entre dos de ellas. Mínimos y máximos, por barra de 5 minutos: el precio que
    de verdad se tocó, que es el que ejecuta una orden programada; una barra sin cotizaciones lleva None."""
    return recorrido_de(cotizaciones(c, simbolo, stamp), stamp)


def recorrido_de(filas, stamp):
    """`recorrido`, con las cotizaciones hasta el corte ya leídas."""
    ultima = indice_barra(stamp)
    curva, minimos, maximos, previa = [], [None] * (ultima + 1), [None] * (ultima + 1), None
    # si empieza a seguirse con la rueda en marcha, lo anterior queda en blanco: no se une la apertura con el primer precio (dec. 142)
    if filas and filas[0]["open_price"] and filas[0]["second"] <= DESDE + 300 + TOLERANCIA:
        curva.append([0, filas[0]["open_price"]])
    for f in filas:
        k = max(0, -(-(f["second"] - TOLERANCIA - DESDE) // 300))  # la barra que la incluye, igual que en `barras`
        # decisión 174: lo operado en vivo desde la cotización anterior. Al dibujo van solo los puntos que se salen de la línea
        vivos = [p for p in f.get("path") or [] if p[1]]
        vistos = [f["price"], *(p for _, p in vivos)]
        extremos = sorted((previa["price"] if previa else f["price"], f["price"]))
        nuevos = [[_posicion(max(s, previa["second"]) if previa else s, ultima), p] for s, p in vivos if not extremos[0] <= p <= extremos[1]]
        for clave, supera in (("low_price", min), ("high_price", max)):
            if previa and f[clave] and previa[clave] and f[clave] != previa[clave] and supera(f[clave], previa[clave], f["price"]) == f[clave]:
                visto = supera(f[clave], *vistos) != f[clave] or f[clave] in vistos
                vistos.append(f[clave])
                if not visto:
                    nuevos.append([_posicion((previa["second"] + f["second"]) / 2, ultima), f[clave]])
        curva += sorted(nuevos, key=lambda x: x[0])
        curva.append([_posicion(f["second"], ultima), f["price"]])
        minimos[k] = min(x for x in (minimos[k], *vistos) if x)
        maximos[k] = max(x for x in (maximos[k], *vistos) if x)
        previa = f
    return curva, minimos, maximos


VIVO_RECIENTE = 900  # segundos hacia atrás en que se leen las operaciones una por una; lo anterior ya está resumido en las cotizaciones


def minutos_de(filas, vivos, n):
    """Lo de cada minuto desde la apertura hasta `n` (decisión 261): último precio, mínimo y máximo vistos, volumen y, en `unseen`, los
    extremos del día que IOL informó sin decir cuándo fueron: [precio, minuto de la consulta anterior].

    El minuto de las 11:33 va de las 11:33:01 a las 11:34:00, la misma tolerancia de las barras: es lo que se conoce cuando se decide.
    Un minuto sin ningún precio lleva None. `vivos`: [(segundo, precio)] de lo operado en vivo."""
    def lugar(seg):
        return max(0, -(-(seg - TOLERANCIA - DESDE) // 60))
    vistos, volumen, ocultos = [[] for _ in range(n + 1)], [0] * (n + 1), [None] * (n + 1)
    puntos = {(s, p) for f in filas for s, p in [(f["second"], f["price"]), *(f.get("path") or [])] if p}
    referencia = filas[-1]["price"] if filas else None
    puntos |= {(s, p) for s, p in vivos if referencia and abs(p / referencia - 1) <= SALTO_DUDOSO}
    ordenados = sorted(puntos)
    segundos = [s for s, _ in ordenados]
    for s, p in ordenados:
        if lugar(s) <= n:
            vistos[lugar(s)].append(p)
    previa = None
    for f in filas:
        k = lugar(f["second"])
        if k > n:
            break
        antes = lugar(previa["second"]) if previa else -1
        volumen[k] += round(max(0, f["volume"] - (previa["volume"] if previa else 0)) / max(1, k - antes))
        if previa:
            tramo = [p for _, p in ordenados[bisect_right(segundos, previa["second"]):bisect_right(segundos, f["second"])]]
            nuevos = [f[c] for c, supera in (("low_price", min), ("high_price", max))
                      if f[c] and previa[c] and f[c] != previa[c] and supera(f[c], previa[c], *tramo) == f[c] and f[c] not in tramo]
            ocultos[k] = [*(ocultos[k] or ()), *([p, antes] for p in nuevos)] or None
        previa = f
    return {"prices": [v[-1] if v else None for v in vistos], "lows": [min(v) if v else None for v in vistos],
            "highs": [max(v) if v else None for v in vistos], "volume": volumen, "unseen": ocultos}


def _vivos(c, simbolo, dia, desde, hasta):
    """[(segundo, precio)] de lo operado en vivo después de `desde` y hasta `hasta`."""
    o = market_trades.c
    return [tuple(x) for x in c.execute(sa.select(o.second, o.price).where(o.symbol == simbolo, o.day == dia, o.second > desde, o.second <= hasta)
                                        .order_by(o.second, o.volume))]


def por_minuto(c, simbolo, stamp, filas=None):
    """`minutos_de` de esa empresa hasta el corte."""
    tope = hasta_minuto(stamp)
    filas = cotizaciones(c, simbolo, stamp, tope) if filas is None else filas
    return minutos_de(filas, _vivos(c, simbolo, stamp[:10], tope - VIVO_RECIENTE, tope), minutos(stamp) - APERTURA)


JUNTAS = 10  # segundos: para el dibujo, de lo operado en ese tramo alcanza con el último precio


def despues_del_corte(c, simbolo, stamp, now):
    """Lo que pasó desde ese corte hasta ahora (decisión 262): [[posición en barras, precio]], para que el dibujo no espere a la próxima
    decisión. No lo mira ningún autor: cada uno lee los precios en su corte."""
    desde, hasta, t = hasta_minuto(stamp), segundo(now), market_ticks.c
    if stamp[:10] != now.date().isoformat() or hasta <= desde:
        return []
    filas = c.execute(sa.select(t.second, t.price, t.path).where(t.symbol == simbolo, t.day == stamp[:10], t.second > desde, t.second <= hasta)
                      .order_by(t.second)).all()
    puntos = {s: p for f in filas for s, p in [*(f.path or ()), (f.second, f.price)] if p and s > desde}
    referencia = filas[-1].price if filas else c.scalar(sa.select(t.price).where(t.symbol == simbolo, t.day == stamp[:10]).order_by(t.second.desc()).limit(1))
    juntas = {s // JUNTAS: (s, p) for s, p in _vivos(c, simbolo, stamp[:10], desde, hasta) if referencia and abs(p / referencia - 1) <= SALTO_DUDOSO}
    puntos |= dict(juntas.values())
    return [[_posicion(s, BARRAS_POR_RUEDA), p] for s, p in sorted(puntos.items())]


def con_minutos(a, filas, stamp, por_minuto_):
    """La empresa del corte con sus precios minuto a minuto y la curva hasta ese minuto. Las barras de 5 minutos no se tocan."""
    n, tope = minutos(stamp) - APERTURA, hasta_minuto(stamp)
    a = simulado.hasta_el_minuto({**a, "minutes": por_minuto_}, n)
    if n % 5:
        siguiente = min(CIERRE, APERTURA + (n // 5 + 1) * 5)
        a["curve"] = [[min(i, round(n / 5, 2)), p] for i, p in recorrido_de(filas, f"{stamp[:10]} {siguiente // 60:02d}:{siguiente % 60:02d}")[0]]
        a["stale"] = filas[-1]["second"] <= tope - 300
    return a


def hasta_minuto(stamp):
    """Como `hasta_segundo`, para un corte que no cae en una barra."""
    return min(CIERRE, minutos(stamp)) * 60 + TOLERANCIA


def _posicion(seg, ultima):
    return round(min(ultima, max(0, (seg - DESDE) / 300)), 2)


def hay_rueda(c, dia):
    return c.scalar(sa.select(market_ticks.c.day).where(market_ticks.c.day == dia).limit(1)) is not None


def historia_en_pesos(diarias, operado, precio, stamp):
    """Si el volumen de la historia de esta empresa viene en pesos y no en cantidad de acciones (decisiones 143 y 152).

    IOL no documenta la unidad y puede no ser la misma para todas, así que se deduce para cada una. Se compara con lo operado hoy
    hasta el corte, que sí viene en acciones: si la historia es en pesos, da de más tantas veces como vale la acción."""
    previos, parte = [d["volume"] for d in diarias[-20:]], (indice_barra(stamp) + 1) / BARRAS_POR_RUEDA
    return operado > 0 and median(previos) * parte / operado > sqrt(precio / 100)


def seguidas(c, account=None):
    """[(símbolo, nombre, tipo)] de las empresas que sigue esa cuenta (decisiones 142 y 168), en el orden en que se agregaron."""
    return [(r["symbol"], r["name"], r["kind"]) for r in listas.leer(c, account, "real")]


def _archivadas_abiertas(c, account, run_id):
    """Las que esa cuenta ya no sigue y su rueda tiene con una propuesta abierta (decisión 159)."""
    abiertas = simulado.en_curso(c, [run_id]) - {s for s, *_ in seguidas(c, account)} if run_id else set()
    return [tuple(r) for r in c.execute(sa.select(watchlist.c.symbol, watchlist.c.name, watchlist.c.kind)
                                        .where(watchlist.c.symbol.in_(abiertas)).order_by(watchlist.c.symbol))] if abiertas else []


def con_precio(c, account=None):
    """Los símbolos que se consultan en IOL: los que sigue cada cuenta conectada y los archivados que todavía tiene que cerrar. Cada
    símbolo una sola vez, aunque lo sigan varias. Con `account`, solo los suyos."""
    conectadas = c.execute(sa.select(iol_accounts.c.account_id, iol_accounts.c.run_id).where(iol_accounts.c.secret != "").order_by(iol_accounts.c.account_id)).all()
    if account is not None:
        conectadas = [f for f in conectadas if f.account_id == account] or [(account, None)]
    return list(dict.fromkeys(s for a, run_id in conectadas for s, *_ in [*seguidas(c, a), *_archivadas_abiertas(c, a, run_id)]))


def _fin_de_semana_y_de_mes(diarias):
    """[[día, cierre]] del último día de cada semana y de cada mes: lo único que miran esas dos tendencias."""
    ultimos = {}
    for d in diarias:
        ultimos[date.fromisoformat(d["day"]).isocalendar()[:2]] = ultimos[d["day"][:7]] = d
    return [[k, x] for k, x in sorted({(d["day"], d["close"]) for d in ultimos.values()})]


class Diarias(list):
    """La historia de una empresa que se reutiliza de un corte al otro (decisión 310): recuerda lo que ya se sacó de ella."""
    __slots__ = ("recordado",)


def _una_vez(diarias, clave, hacer):
    """`hacer()`, una sola vez si la historia es de las que se reutilizan."""
    if not isinstance(diarias, Diarias):
        return hacer()
    if not hasattr(diarias, "recordado"):
        diarias.recordado = {}
    if clave not in diarias.recordado:
        diarias.recordado[clave] = hacer()
    return diarias.recordado[clave]


def curva_anual(diarias, precio):
    """La historia en el formato de `scenario.snapshot`: el último año día por día y, aparte, lo anterior resumido (decisión 179)."""
    anio = diarias[-RUEDAS:]
    return {"annual": [*(d["close"] for d in anio), precio], "annual_dates": [d["day"] for d in anio], "annual_version": "iol",
            "older_closes": _una_vez(diarias, "older", lambda: _fin_de_semana_y_de_mes(diarias[:-RUEDAS]))}


def rango_anual(diarias):
    """[[mínimo, máximo]] de cada rueda de `curva_anual`, None en la que no se conocen. Vacío si no hay ninguno (decisión 285)."""
    rango = _una_vez(diarias, "rango", lambda: [[d["low"], d["high"]] if d.get("low") and d.get("high") else None for d in diarias[-RUEDAS:]])
    return {"annual_range": rango} if any(rango) else {}


def empresa(simbolo, nombre, tipo, filas, diarias, stamp):
    """Una empresa en el formato de `scenario.snapshot`, con las cotizaciones y la historia que se conocían en ese corte."""
    precios, volumen, acumulados, faltan, al_dia = barras_de(filas, stamp)
    curva, minimos, maximos = recorrido_de(filas, stamp)
    en_pesos = historia_en_pesos(diarias, acumulados[-1], precios[-1], stamp)
    return dict(curve=curva, lows=minimos, highs=maximos, symbol=simbolo, name=nombre, kind=tipo, lots=[],
                annual_volume=[round(d["volume"] * 100 / d["close"]) if en_pesos else d["volume"] for d in diarias[-RUEDAS:]],
                annual_volume_source="pesos" if en_pesos else "acciones",
                prices=precios, volume=volumen, volume_day=acumulados, missing=faltan, stale=not al_dia, preopen=False, **curva_anual(diarias, precios[-1]), **indicators(precios))


def historia(c, simbolo, dia):
    """Las ruedas anteriores a ese día, hasta `ANIOS` años."""
    return c.execute(sa.select(market_daily).where(market_daily.c.symbol == simbolo, market_daily.c.day < dia)
                     .order_by(market_daily.c.day)).mappings().all()


_IMPORTADAS = WeakKeyDictionary()  # {base: {(símbolo, día, cuándo se trajo, detalle, barras): cotizaciones}}: leerlas en cada corte era de lo más lento
_CANDADO = Lock()  # el motor y la comparación usan estas memorias a la vez


def _recordar(leidas, clave, valor, tope):
    with _CANDADO:
        while len(leidas) >= tope:
            leidas.pop(next(iter(leidas)))
        leidas[clave] = valor


_RUEDAS_LEIDAS = WeakKeyDictionary()  # {base: {(símbolo, día, cotizaciones, última): (precios, mínimos, máximos)}}: un día terminado no cambia


_CIERRES_ANTICIPADOS = WeakKeyDictionary()  # {base: {(día, espera): segundo de la última operación o None}}: un día terminado no cambia


def cierre_anticipado(c, dia):
    """El segundo de la última operación si ese día, ya terminado, la bolsa cerró antes (decisión 236). None en una rueda completa.
    Usa el mismo reconocimiento que en vivo (decisión 194), con todas las empresas grabadas ese día."""
    t, espera = market_ticks.c, settings.get(c, cierre.CLAVE) * 60
    vistos = _CIERRES_ANTICIPADOS.setdefault(c.engine, {})
    if (dia, espera) not in vistos:
        empresas = {}
        for f in c.execute(sa.select(t.symbol, t.second, t.volume, t.path).where(t.day == dia).order_by(t.symbol, t.second)).mappings():
            empresas.setdefault(f["symbol"], []).append(f)
        vistos[dia, espera] = cierre.sin_operaciones_desde(list(empresas.values()), CIERRE * 60 + TOLERANCIA, espera)
    return vistos[dia, espera]


def rueda_terminada(filas, dia, ultima=None):
    """(precios, mínimos, máximos) de 5 minutos de una rueda entera; una barra sin dato va en None. `ultima`: el segundo de la última
    operación si la bolsa cerró antes. Lo que IOL siguió informando después repite el último precio: no son barras de la rueda."""
    hora = f"{dia} {CIERRE // 60:02d}:{CIERRE % 60:02d}"
    precios, _, _, faltan, _ = barras_de(filas, hora)
    series = [None if i in faltan else p for i, p in enumerate(precios)], *recorrido_de(filas, hora)[1:]
    if ultima is None:
        return series
    abiertas = max(0, barra(ultima)) + 1
    return tuple([x if i < abiertas else None for i, x in enumerate(serie)] for serie in series)


def ruedas_de(c, simbolo, dia, cuantas):
    """Las últimas `cuantas` ruedas guardadas antes de ese día, de la más vieja a la última, como las da `rueda_terminada`."""
    t, desde = market_ticks.c, (date.fromisoformat(dia) - timedelta(days=velas.dias_corridos(cuantas))).isoformat()
    claves = c.execute(sa.select(t.symbol, t.day, sa.func.count(), sa.func.max(t.second)).where(t.symbol == simbolo, t.day >= desde, t.day < dia)
                       .group_by(t.symbol, t.day).order_by(t.day.desc()).limit(cuantas)).all()
    i, versiones = imported_days.c, {clave[1]: tuple(clave) for clave in claves}
    for traido in c.execute(sa.select(i.day, i.fetched_at).where(i.symbol == simbolo, i.day >= desde, i.day < dia)):  # decisión 195
        versiones[traido.day] = (*versiones.get(traido.day, (simbolo, traido.day)), "importado", traido.fetched_at)
    leidas, ruedas = _RUEDAS_LEIDAS.setdefault(c.engine, {}), []
    for version in (versiones[d] for d in sorted(versiones)[-cuantas:]):
        ultima = cierre_anticipado(c, version[1])
        clave = *version, ultima
        rueda = leidas.get(clave)
        if rueda is None:
            rueda = rueda_terminada(guardadas(c, simbolo, clave[1]), clave[1], ultima)
            _recordar(leidas, clave, rueda, 1200)  # la simulación y su comparación pueden ir por días distintos
        ruedas.append(rueda)
    return ruedas


def anteriores(leer, stamp):
    """Lo que cada empresa lleva de sus ruedas anteriores: las barras que usa Elder (decisión 191) y cuánto suele moverse desde esta hora
    hasta el cierre (decisión 198). `leer(cuantas)` da esas ruedas."""
    return {"previas": velas.previas(leer(velas.RUEDAS)), "alcance": velas.alcance(leer(velas.RUEDAS_ALCANCE), indice_barra(stamp))}


def snapshot(c, stamp, account=None, run_id=None, fino=False):
    """Mismo formato que `scenario.snapshot`, con precios de IOL. Solo las empresas con precio e historia. Con `run_id`, también las
    archivadas que esa rueda tiene que cerrar, marcadas para que no se compren (decisión 159). `fino`: además, los precios de cada
    minuto (decisión 261); hace falta si `stamp` no cae en una barra de 5."""
    assets, vistas, archivadas = [], [], _archivadas_abiertas(c, account, run_id)
    for simbolo, nombre, tipo in [*seguidas(c, account), *archivadas]:
        todas, diarias = cotizaciones(c, simbolo, stamp, hasta_minuto(stamp) if fino else None), historia(c, simbolo, stamp[:10])
        vistas.append(todas)
        filas = [f for f in todas if f["second"] <= hasta_segundo(stamp)] if fino else todas
        if filas and diarias:
            archivada = {"archived": True} if (simbolo, nombre, tipo) in archivadas else {}
            propia = empresa(simbolo, nombre, tipo, filas, diarias, stamp)
            assets.append(archivada | (con_minutos(propia, todas, stamp, por_minuto(c, simbolo, stamp, todas)) if fino else propia) | anteriores(partial(ruedas_de, c, simbolo, stamp[:10]), stamp))
    alertas = []
    atrasadas = [a["symbol"] for a in assets if a["stale"]]
    if atrasadas:
        alertas.append(f"IOL no dio precio a las {stamp[11:]} de {', '.join(atrasadas)}: en este corte no se decidió sobre eso.")
    data = {"assets": assets, "orders": [], "cash": 0, "reserved": 0, "available": 0, "realized": 0, "openResult": 0, "fees": 0, "alerts": alertas}
    return cierre.marcar(c, data, vistas, stamp, hasta_minuto(stamp) if fino else hasta_segundo(stamp))


def primero_las_atrasadas(c, simbolos, dia):
    """Las mismas empresas, empezando por la que hace más que no tiene precio hoy."""
    ultimo = dict(c.execute(sa.select(market_ticks.c.symbol, sa.func.max(market_ticks.c.second)).where(market_ticks.c.day == dia).group_by(market_ticks.c.symbol)).all())
    return sorted(simbolos, key=lambda s: ultimo.get(s, -1))


def dias_guardados(c, hasta=None, cantidad=20):
    q = sa.select(market_ticks.c.day).distinct()
    if hasta:
        q = q.where(market_ticks.c.day <= hasta)
    return sorted(c.scalars(q.order_by(market_ticks.c.day.desc()).limit(cantidad)))


def pedir_historia(cli, simbolo, hoy):
    """Las barras diarias de `ANIOS` años. IOL no documenta un máximo: si rechaza el pedido, o lo que devuelve no llega hasta estos
    días, se pide solo el último año."""
    ayer = (hoy - timedelta(days=1)).isoformat()
    try:
        largas = cli.historia(simbolo, (hoy - timedelta(days=366 * ANIOS)).isoformat(), ayer)
        serie = cierres(largas, hoy, simbolo)[0]
    except IolError as e:
        if e.codigo not in ("NO_EXISTE", "RESPUESTA"):
            raise
        serie = []
    if serie and serie[-1][0] >= (hoy - timedelta(days=15)).isoformat():
        return largas
    return cli.historia(simbolo, (hoy - timedelta(days=375)).isoformat(), ayer)


def en_horario(now):
    """Lunes a viernes de 10:30 a 18:00. Los feriados se reconocen después: IOL no trae cotizaciones de hoy."""
    return date.weekday(now.date()) < 5 and DESDE <= segundo(now) <= HASTA + TOLERANCIA
