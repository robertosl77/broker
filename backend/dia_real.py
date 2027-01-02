"""Simular con un día real ya grabado, en lugar de una curva inventada (decisión 173).

Los días salen de tres lugares: las cotizaciones que este Broker tomó de IOL, el último mes que trae de Yahoo (decisión 195) y lo que la
cuenta trajo de otra PC con el archivo de «Descargar jornada». Si un día está en varios vale el archivo y, sin él, lo de IOL con los
tramos que falten completados con Yahoo (decisión 268). En cada corte se ve lo que se sabía a esa hora: ni una cotización
posterior ni un cierre diario de ese día en adelante. Las cuentas con los precios son las mismas de Real (`iol/mercado.py`)."""

import re
from datetime import date, datetime, timedelta
from functools import lru_cache, partial
from statistics import median
from threading import RLock
from weakref import WeakKeyDictionary

import sqlalchemy as sa

from . import empresas_sim, historial, scenario, settings, velas
from .iol import cierre, mercado
from .scenario import indicators
from .simulation_inputs import APERTURA, BARRAS_POR_RUEDA, indice_barra, minutos
from .store import imported_days, market_daily, market_ticks, replay_days

CAMPOS = mercado.CAMPOS
OFRECIDOS = 400  # los días más recientes que se listan
FORMATO = "broker-jornada-1"
_LEIDAS = WeakKeyDictionary()  # ruedas anteriores ya leídas; se olvidan al traer un archivo
_CADENAS, _CANDADO = WeakKeyDictionary(), RLock()  # días inventados después de los reales
HISTORIA = mercado.ANIOS * mercado.RUEDAS  # ruedas diarias que lleva un día inventado, las mismas que uno real
MAXIMO = 10**12  # centavos o acciones: más que eso no es un dato de la bolsa


def disponibles(c, account, now=None):
    """[{day, symbols, coverage}] de los días que se pueden simular, del más nuevo al más viejo. Solo cuentan las empresas que sigue la
    simulación de esa cuenta. `coverage`: qué parte de la rueda tiene precio, en %."""
    siguen = [s for s, *_ in empresas_sim.seguidas(c, account)]
    r, recientes = replay_days.c, dias(c, account, now)[-OFRECIDOS:]
    barras = {}
    for (simbolo, dia), n in historial.barras_por_dia(c, siguen, recientes[0] if recientes else "").items():
        barras.setdefault(dia, {})[simbolo] = n
    for dia, simbolo, ticks in c.execute(sa.select(r.day, r.symbol, r.ticks).where(
            r.account_id == account, r.symbol.in_(siguen)).order_by(r.day.desc())):
        barras.setdefault(dia, {})[simbolo] = len({mercado.barra(x[0]) for x in ticks})
    return [{"day": d, "symbols": [s for s in siguen if s in de], "coverage": min(100, round(100 * sum(de.values()) / len(de) / (BARRAS_POR_RUEDA + 1)))}
            for d, de in sorted(barras.items(), reverse=True)[:OFRECIDOS] if historial.terminada(d, now)]


def dias(c, account, now=None, desde=""):
    """Los días que se pueden simular, en orden, a partir de `desde`."""
    siguen = [s for s, *_ in empresas_sim.seguidas(c, account)]
    r = replay_days.c
    todos = {*(d for t in (market_ticks.c, imported_days.c) for d in c.scalars(sa.select(t.day).where(t.symbol.in_(siguen), t.day >= desde).distinct())),
             *c.scalars(sa.select(r.day).where(r.account_id == account, r.symbol.in_(siguen), r.day >= desde).distinct())}
    return sorted(d for d in todos if historial.terminada(d, now))


def proximo(c, account, dia, now=None):
    return next((d for d in dias(c, account, now, dia) if d > dia), None)


def _paso(cotizaciones, barras):
    """Cada cuántos minutos hay un precio, según cuántos entran en promedio en una barra de 5."""
    por_barra = cotizaciones / barras
    return 1 if por_barra >= 3.5 else 2 if por_barra >= 2 else 5


def detalle(c, account, dia, simbolos=None):
    """Cada cuántos minutos hay precio ese día (decisión 268): 1, 2 o 5. Si las empresas no coinciden, el más lento: nadie decide más
    rápido que los precios. 5 si no hay nada grabado."""
    siguen = simbolos if simbolos is not None else [s for s, *_ in empresas_sim.seguidas(c, account)]
    r, t, i = replay_days.c, market_ticks.c, imported_days.c
    pasos = {}
    for s, bars, paso in c.execute(sa.select(i.symbol, i.bars, i.step).where(i.day == dia, i.symbol.in_(siguen))):
        pasos[s] = paso, bars
    for s, n, barras in c.execute(sa.select(t.symbol, sa.func.count(), sa.func.count(sa.distinct(mercado.barra(t.second)))).where(
            t.day == dia, t.symbol.in_(siguen), t.second <= mercado.HASTA + mercado.TOLERANCIA).group_by(t.symbol)):
        completa = s in pasos and historial.barras_por_dia(c, [s], dia).get((s, dia), 0) > barras  # Yahoo cubre algún tramo
        pasos[s] = max(_paso(n, barras), pasos[s][0] if completa else 1), barras
    for s, ticks in c.execute(sa.select(r.symbol, r.ticks).where(r.account_id == account, r.day == dia, r.symbol.in_(siguen))):
        pasos[s] = _paso(len(ticks), len({mercado.barra(x[0]) for x in ticks})), 0
    return max((p for p, _ in pasos.values()), default=5)


def _guardado(c, account, simbolo, dia, azar=None):
    """(cotizaciones, historia diaria, si terminan con las de Yahoo) de esa empresa ese día. Sin datos, dos listas vacías. Con `azar`,
    los días posteriores a los reales son inventados."""
    if azar and dia >= azar[0]:
        return *_inventado(c, account, simbolo, dia, azar), False
    r = replay_days.c
    traido = c.execute(sa.select(r.ticks, r.daily).where(r.account_id == account, r.day == dia, r.symbol == simbolo)).first()
    if traido:
        return mercado.como_filas(traido.ticks), [dict(zip(("day", "close", "volume"), x)) for x in traido.daily], False
    filas = mercado.completar(mercado.cotizaciones(c, simbolo, f"{dia} 18:00"), mercado.importadas(c, simbolo, dia))
    return filas, mercado.historia(c, simbolo, dia) if filas else [], bool(filas) and "yahoo" in filas[-1]


def _ruedas(c, account, simbolo, dia, azar, cuantas):
    """Las ruedas anteriores que se tengan (decisiones 191 y 198), con la misma preferencia que `_guardado`."""
    if azar and dia >= azar[0]:
        cadena = _cadena(c, account, simbolo, dia, azar)
        inventadas = [_rueda_inventada(simbolo, d, azar[1], *cadena["ruedas"][d]) for d in [d for d in cadena["ruedas"] if d < dia][-cuantas:]] if cadena else []
        faltan = cuantas - len(inventadas)
        return (_ruedas(c, account, simbolo, azar[0], None, faltan) if faltan else []) + inventadas
    r, desde = replay_days.c, (date.fromisoformat(dia) - timedelta(days=velas.dias_corridos(cuantas))).isoformat()
    traidos = {*c.scalars(sa.select(r.day).where(r.account_id == account, r.symbol == simbolo, r.day >= desde, r.day < dia))}
    if not traidos:
        return mercado.ruedas_de(c, simbolo, dia, cuantas)
    propios = {d for t in (market_ticks.c, imported_days.c) for d in c.scalars(sa.select(t.day).where(t.symbol == simbolo, t.day >= desde, t.day < dia).distinct())}
    leidas = _LEIDAS.setdefault(c.engine, {})
    ruedas = []
    for d in sorted(traidos | propios)[-cuantas:]:
        clave = account, simbolo, d
        if clave not in leidas:
            while len(leidas) >= 400:
                leidas.pop(next(iter(leidas)))
            leidas[clave] = mercado.rueda_terminada(_guardado(c, account, simbolo, d)[0], d, mercado.cierre_anticipado(c, d))
        ruedas.append(leidas[clave])
    return ruedas


# --- después del último día real (decisión 209) --------------------------------------------------------
def _cadena(c, account, simbolo, dia, azar):
    """Los días inventados de esa empresa hasta `dia`, a partir de su último cierre real: {base: historia diaria real, ruedas: {día: (precios,
    volúmenes)}}. None si no tiene ningún día real. Lo ya inventado se recuerda; con el mismo número sale siempre lo mismo."""
    desde, curva = azar
    cadenas, clave = _CADENAS.setdefault(c.engine, {}), (account, simbolo, desde, curva)
    with _CANDADO:
        cadena = cadenas.get(clave)
        if cadena is None:
            r = replay_days.c
            reales = sorted({*(d for t in (market_ticks.c, imported_days.c) for d in c.scalars(sa.select(t.day).where(t.symbol == simbolo, t.day < desde).distinct())),
                             *c.scalars(sa.select(r.day).where(r.account_id == account, r.symbol == simbolo, r.day < desde))})[-10:]
            leidos = [(d, *_guardado(c, account, simbolo, d)[:2]) for d in reales]
            leidos = [x for x in leidos if x[1] and x[2]]
            if not leidos:
                return None
            ultimo, filas, diarias = leidos[-1]
            cierre, operado = filas[-1]["price"], round(median(f[-1]["volume"] for _, f, _ in leidos))
            # la historia puede venir en pesos (decisión 143): lo inventado se anota en la misma unidad
            unidad = cierre / 100 if mercado.historia_en_pesos(diarias, operado, cierre, f"{ultimo} 18:00") else 1
            base = [{k: d.get(k) for k in ("day", "close", "volume", "low", "high")} for d in diarias] + [{"day": ultimo, "close": cierre, "volume": round(filas[-1]["volume"] * unidad), **_vistos(filas)}]
            while len(cadenas) >= 100:
                cadenas.pop(next(iter(cadenas)))
            cadena = cadenas[clave] = {"base": base, "cierre": cierre, "operado": operado, "unidad": unidad, "ruedas": {}, "diarias": {}}
        ruedas = cadena["ruedas"]
        d = next(reversed(ruedas), None)  # se agregan en orden
        while d is None or d < dia:
            d, previo = (scenario.dia_habil_siguiente(d), ruedas[d][0][-1]) if d else (desde, cadena["cierre"])
            precios, volumen = scenario.continuar(d, simbolo, previo, curva)
            # `continuar` da de 100 a 2.400 acciones por barra: se lleva a lo que esa empresa opera de verdad
            ruedas[d] = tuple(precios), tuple(round(v * cadena["operado"] / 1250 / len(volumen)) for v in volumen)
            cadena["diarias"][d] = {"day": d, "close": precios[-1], "volume": round(sum(ruedas[d][1]) * cadena["unidad"]), "low": min(precios), "high": max(precios)}
    return cadena


def _vistos(filas):
    """El mínimo y el máximo de esas cotizaciones."""
    precios = [p for f in filas for p in (f["price"], *(x[1] for x in f.get("path") or ())) if p]
    return {"low": min(precios), "high": max(precios)}


@lru_cache(maxsize=256)
def _ticks_inventados(simbolo, dia, curva, precios, volumen):
    """Una cotización por minuto, como las que graba Broker de IOL."""
    movida = 2 if simbolo in scenario.en_juego(dia, curva, simbolo) else 1
    ticks, antes = [], [sum(volumen[:k]) for k in range(len(volumen) + 1)]
    for pos, precio in scenario.recorrido(dia, simbolo, precios, curva, movida)[0]:
        k = -int(-pos // 1)
        ticks.append([round(APERTURA * 60 + pos * 300), precio, round(antes[k + 1] - volumen[k] * (k - pos)), precios[0], None, None, None])
    return mercado.como_filas(ticks)


@lru_cache(maxsize=1024)
def _rueda_inventada(simbolo, dia, curva, precios, volumen):
    return mercado.rueda_terminada(_ticks_inventados(simbolo, dia, curva, precios, volumen), dia)


def _inventado(c, account, simbolo, dia, azar):
    cadena = _cadena(c, account, simbolo, dia, azar)
    if not cadena:
        return [], []
    previas = [x for d, x in cadena["diarias"].items() if d < dia]
    return _ticks_inventados(simbolo, dia, azar[1], *cadena["ruedas"][dia]), (cadena["base"] + previas)[-HISTORIA:]


def _sin_precio(simbolo, nombre, tipo, diarias, stamp):
    """Antes de la primera cotización del día: el último cierre, sin decidir sobre él. Con la rueda abierta esas barras faltan."""
    cierre, n, abierta = diarias[-1]["close"], indice_barra(stamp) + 1, minutos(stamp) >= APERTURA
    return dict(symbol=simbolo, name=nombre, kind=tipo, lots=[], annual_volume=[d["volume"] for d in diarias[-mercado.RUEDAS:]], prices=[cierre] * n, volume=[0] * n,
                missing=list(range(n)) if abierta else [], stale=abierta, preopen=not abierta, **mercado.curva_anual(diarias, cierre), **indicators([cierre] * n))


def _terminar(assets, importadas, stamp):
    """Anota hasta qué hora hay precios de las empresas importadas (`closes_at`) y, pasada esa hora, que su rueda terminó (`ended`)."""
    if not importadas:
        return []
    fin, terminadas = historial.ultimo_precio(importadas.values()), []
    for a in assets:
        if a["symbol"] in importadas:
            a["closes_at"] = fin
            if minutos(stamp) >= fin:
                a |= {"ended": True, "stale": True}
                terminadas.append(a["symbol"])
    return [f"Ese día hay precios hasta las {fin // 60}:{fin % 60:02d} de {', '.join(terminadas)}."] if terminadas else []


def por_minuto(c, account, simbolo, stamp):
    """Los precios de cada minuto de esa empresa hasta el corte, en un día real."""
    filas = [f for f in _guardado(c, account, simbolo, stamp[:10])[0] if f["second"] <= mercado.hasta_minuto(stamp)]
    return mercado.minutos_de(filas, (), minutos(stamp) - APERTURA)


_DEL_DIA = WeakKeyDictionary()  # {base: (versión de lo grabado, {(qué, cuenta, empresa, día, …): valor})}


def _version(c, account, dia):
    """Lo que cambia si se trae otra historia, otro día de Yahoo o un archivo de otra PC; None si ese día todavía puede recibir precios."""
    if dia >= datetime.now(mercado.ZONA).date().isoformat():
        return None
    d, i, r = market_daily.c, imported_days.c, replay_days.c
    traidos = c.execute(sa.select(r.day, r.symbol, sa.func.length(sa.cast(r.ticks, sa.Text)), sa.func.length(sa.cast(r.daily, sa.Text))).where(r.account_id == account).order_by(r.day, r.symbol)).all()
    return (tuple(c.execute(sa.select(sa.func.count(), sa.func.max(d.fetched), sa.func.sum(d.close), sa.func.sum(d.volume))).one()),
            tuple(c.execute(sa.select(sa.func.count(), sa.func.max(i.fetched_at), sa.func.sum(i.bars))).one()), tuple(map(tuple, traidos)),
            settings.get(c, cierre.CLAVE))


def _reutilizar(c, account, dia, azar):
    """Una función `(clave, leer)` que lee de la base una sola vez lo que no cambia entre dos cortes de un día real ya terminado
    (decisión 310): sus precios, su historia y sus ruedas anteriores. Releerlos en cada corte era un tercio de la simulación."""
    if azar and dia >= azar[0]:
        return lambda clave, leer: leer()
    version = settings.recordado(c, ("grabado", account, dia), lambda: _version(c, account, dia))
    if version is None:
        return lambda clave, leer: leer()
    with _CANDADO:
        if _DEL_DIA.get(c.engine, (None,))[0] != version:
            _DEL_DIA[c.engine] = version, {}
            _LEIDAS.pop(c.engine, None)
        memoria = _DEL_DIA[c.engine][1]

    def una_vez(clave, leer):
        clave = account, dia, *clave
        if clave not in memoria:
            valor = leer()
            with _CANDADO:
                while len(memoria) >= 6000:
                    memoria.pop(next(iter(memoria)))
                memoria[clave] = valor
            return valor
        return memoria[clave]
    return una_vez


def _con_historia(guardado):
    filas, diarias, importada = guardado
    return filas, mercado.Diarias(diarias), importada


def snapshot(c, account, stamp, empresas, azar=None, fino=False):
    """Mismo formato que `scenario.snapshot`. Una empresa sin precios de ese día no aparece. `azar`: (día desde el que los precios son
    inventados, número de curva), si la simulación siguió después del último día real (decisión 209). `fino`: además, los precios de cada minuto, como en Real (decisión 268); hace falta
    si `stamp` no cae en una barra de 5."""
    abierta = minutos(stamp) >= APERTURA
    assets, vistas, importadas, limite = [], [], {}, (mercado.hasta_minuto if fino else mercado.hasta_segundo)(stamp) if abierta else 0
    una_vez = _reutilizar(c, account, stamp[:10], azar)
    for simbolo, nombre, tipo, *_ in empresas:
        todas, diarias, importada = una_vez(("precios", simbolo), lambda: _con_historia(_guardado(c, account, simbolo, stamp[:10], azar)))  # noqa: B023 - se usa en el momento
        if not todas or not diarias:
            continue
        if importada:
            importadas[simbolo] = todas
        conocidas = [f for f in todas if f["second"] <= limite]
        filas = [f for f in conocidas if f["second"] <= mercado.hasta_segundo(stamp)] if abierta else []
        vistas.append(conocidas)
        # lo de las barras de 5 minutos no cambia entre dos cortes de la misma barra
        asset = una_vez(("barras", simbolo, nombre, tipo, indice_barra(stamp)), partial(mercado.empresa, simbolo, nombre, tipo, filas, diarias, stamp)) if filas else _sin_precio(simbolo, nombre, tipo, diarias, stamp)
        if fino and filas:
            asset = mercado.con_minutos(asset, conocidas, stamp, mercado.minutos_de(conocidas, (), minutos(stamp) - APERTURA))  # lo vivo ya está resumido en cada cotización
        if not filas and "yahoo" in todas[0]:  # Yahoo empieza a las 11:00 (decisión 195): no es una falla
            asset["preopen"] = True
        assets.append(asset | mercado.rango_anual(diarias) | una_vez(("ruedas", simbolo, indice_barra(stamp)), partial(
            mercado.anteriores, partial(_ruedas, c, account, simbolo, stamp[:10], azar), stamp)))
    alertas = _terminar(assets, importadas, stamp)
    atrasadas = [a["symbol"] for a in assets if a["stale"] and not a.get("ended") and not a["preopen"]]
    alertas += [f"No hay precio grabado a las {stamp[11:]} de {', '.join(atrasadas)}: en este corte no se decidió sobre eso."] if atrasadas else []
    data = {"assets": assets, "orders": [], "cash": 0, "reserved": 0, "available": 0, "realized": 0, "openResult": 0, "fees": 0, "alerts": alertas}
    return cierre.marcar(c, data, vistas, stamp, limite)


# --- traer un día de otra PC -------------------------------------------------------------------------
def _entero(x, minimo=0):
    if isinstance(x, bool) or not isinstance(x, int) or not minimo <= x < MAXIMO:
        raise ValueError
    return x


def _camino(x):
    """El mínimo y el máximo de lo operado antes de esa cotización (decisión 174), si el archivo los trae."""
    if x is None:
        return None
    if len(x) > 2:
        raise ValueError
    return [[_entero(s), _entero(p, 1)] for s, p in x]


def _muestras(p):
    """Las cotizaciones del archivo. Los descargados antes de la decisión 173 solo traen una por barra de 5 minutos, y los anteriores a la
    174, ningún precio entre una cotización y la siguiente."""
    if p.get("muestras"):
        filas = [[_entero(s), _entero(precio, 1), _entero(volumen), *(None if x is None else _entero(x, 1) for x in resto[:3]), *([_camino(resto[3])] if len(resto) == 4 else [None] * (4 - len(resto)))]
                 for s, precio, volumen, *resto in p["muestras"]]
        if any(len(x) not in (len(CAMPOS) - 1, len(CAMPOS)) for x in p["muestras"]) or any(len(f) != len(CAMPOS) or f[0] >= 86400 for f in filas):
            raise ValueError
    else:
        faltan = set(p.get("missing") or ())
        filas = [[(APERTURA + 5 * i) * 60, _entero(precio, 1), _entero(volumen), None, None, None, None]
                 for i, (precio, volumen) in enumerate(zip(p["prices"], p["volume_day"], strict=True)) if i not in faltan]
        if len(p["prices"]) > BARRAS_POR_RUEDA + 1:
            raise ValueError
    return sorted({f[0]: f for f in filas}.values())


def _historia(p, dia):
    fechas = [date.fromisoformat(d).isoformat() for d in p["annual_dates"]]
    # el último valor de `annual` es el precio del día, no un cierre anterior
    filas = [[d, _entero(cierre, 1), _entero(v)] for d, cierre, v in zip(fechas, p["annual"][:len(fechas)], p["annual_volume"], strict=True)]
    # lo anterior al último año (decisión 179) viaja resumido y sin volumen; solo vale delante de un año completo
    viejas = [[date.fromisoformat(d).isoformat(), _entero(cierre, 1), 0] for d, cierre in p.get("older_closes") or ()]
    filas = sorted(f for f in filas if f[0] < dia)[-mercado.RUEDAS:]
    return (sorted(f for f in viejas if f[0] < filas[0][0]) if len(filas) == mercado.RUEDAS else []) + filas


def traer(c, account, archivo, now=None):
    """Guarda el día de un archivo de «Descargar jornada». Devuelve (día, empresas que se van a ver, empresas que la simulación no sigue)."""
    if archivo.get("formato") != FORMATO:
        raise ValueError("Ese archivo no es de «Descargar jornada».")
    if archivo.get("fuente"):
        raise ValueError("Ese archivo es de una simulación. Hace falta el que se descarga estando en «Real».")
    try:
        dia, filas = date.fromisoformat(archivo["dia"]).isoformat(), []
        for p in archivo["precios"]:
            if not re.fullmatch(r"[A-Z0-9.]{1,12}", p["symbol"]):
                raise ValueError
            ticks, diarias = _muestras(p), _historia(p, dia)
            if ticks and diarias:
                filas.append({"account_id": account, "day": dia, "symbol": p["symbol"], "ticks": ticks, "daily": diarias})
        if not filas or len({f["symbol"] for f in filas}) != len(filas):
            raise ValueError
    except (KeyError, TypeError, ValueError, AttributeError):
        raise ValueError("El archivo está incompleto o dañado. Volvé a descargarlo.") from None
    if not historial.terminada(dia, now):
        raise ValueError("Esa rueda todavía no terminó. Descargá el archivo después de las 18:05.")
    c.execute(replay_days.delete().where(replay_days.c.account_id == account, replay_days.c.day == dia))
    c.execute(replay_days.insert(), filas)
    _LEIDAS.pop(c.engine, None)
    siguen = {s for s, *_ in empresas_sim.seguidas(c, account)}
    simbolos = [f["symbol"] for f in filas]
    return dia, [s for s in simbolos if s in siguen], [s for s in simbolos if s not in siguen]
