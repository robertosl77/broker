"""Simular con un día real ya grabado, en lugar de una curva inventada (decisión 173).

Los días salen de tres lugares: las cotizaciones que este Broker tomó de IOL, el último mes que trae de Yahoo (decisión 195) y lo que la
cuenta trajo de otra PC con el archivo de «Descargar jornada». Si un día está en varios vale el archivo y, sin él, el más completo. En cada corte se ve lo que se sabía a esa hora: ni una cotización
posterior ni un cierre diario de ese día en adelante. Las cuentas con los precios son las mismas de Real (`iol/mercado.py`)."""

import re
from datetime import date, datetime, timedelta
from functools import partial
from weakref import WeakKeyDictionary

import sqlalchemy as sa

from . import empresas_sim, historial, velas
from .iol import cierre, mercado
from .scenario import indicators
from .simulation_inputs import APERTURA, BARRAS_POR_RUEDA, CIERRE, indice_barra, minutos
from .store import imported_days, market_ticks, replay_days

CAMPOS = mercado.CAMPOS
OFRECIDOS = 60  # los días más recientes que se listan
FORMATO = "broker-jornada-1"
_LEIDAS = WeakKeyDictionary()  # ruedas anteriores ya leídas; se olvidan al traer un archivo
MAXIMO = 10**12  # centavos o acciones: más que eso no es un dato de la bolsa


def _terminada(dia, now=None):
    now = now or datetime.now(mercado.ZONA)
    return dia < now.date().isoformat() or dia == now.date().isoformat() and now.hour * 60 + now.minute > CIERRE + 1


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
            for d, de in sorted(barras.items(), reverse=True)[:OFRECIDOS] if _terminada(d, now)]


def dias(c, account, now=None, desde=""):
    """Los días que se pueden simular, en orden, a partir de `desde`."""
    siguen = [s for s, *_ in empresas_sim.seguidas(c, account)]
    r = replay_days.c
    todos = {*(d for t in (market_ticks.c, imported_days.c) for d in c.scalars(sa.select(t.day).where(t.symbol.in_(siguen), t.day >= desde).distinct())),
             *c.scalars(sa.select(r.day).where(r.account_id == account, r.symbol.in_(siguen), r.day >= desde).distinct())}
    return sorted(d for d in todos if _terminada(d, now))


def proximo(c, account, dia, now=None):
    return next((d for d in dias(c, account, now, dia) if d > dia), None)


def _guardado(c, account, simbolo, dia):
    """(cotizaciones, historia diaria, si se importaron de Yahoo) de esa empresa ese día. Sin datos, dos listas vacías."""
    r = replay_days.c
    traido = c.execute(sa.select(r.ticks, r.daily).where(r.account_id == account, r.day == dia, r.symbol == simbolo)).first()
    if traido:
        return mercado.como_filas(traido.ticks), [dict(zip(("day", "close", "volume"), x)) for x in traido.daily], False
    traidas = mercado.importadas(c, simbolo, dia)
    filas = traidas or mercado.cotizaciones(c, simbolo, f"{dia} 18:00")
    return filas, mercado.historia(c, simbolo, dia) if filas else [], bool(traidas)


def _ruedas(c, account, simbolo, dia, cuantas):
    """Las ruedas anteriores que se tengan (decisiones 191 y 198), con la misma preferencia que `_guardado`."""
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
            leidas[clave] = mercado.rueda_terminada(_guardado(c, account, simbolo, d)[0], d)
        ruedas.append(leidas[clave])
    return ruedas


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


def snapshot(c, account, stamp, empresas):
    """Mismo formato que `scenario.snapshot`. Una empresa sin precios de ese día no aparece."""
    assets, vistas, importadas, limite = [], [], {}, mercado.hasta_segundo(stamp) if minutos(stamp) >= APERTURA else 0
    for simbolo, nombre, tipo, *_ in empresas:
        todas, diarias, importada = _guardado(c, account, simbolo, stamp[:10])
        if not todas or not diarias:
            continue
        if importada:
            importadas[simbolo] = todas
        filas = [f for f in todas if f["second"] <= limite]
        vistas.append(filas)
        asset = mercado.empresa(simbolo, nombre, tipo, filas, diarias, stamp) if filas else _sin_precio(simbolo, nombre, tipo, diarias, stamp)
        if importada and not filas:  # Yahoo empieza a las 11:00 (decisión 195): no es una falla
            asset["preopen"] = True
        assets.append(asset | mercado.anteriores(partial(_ruedas, c, account, simbolo, stamp[:10]), stamp))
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
    if not _terminada(dia, now):
        raise ValueError("Esa rueda todavía no terminó. Descargá el archivo después de las 18:05.")
    c.execute(replay_days.delete().where(replay_days.c.account_id == account, replay_days.c.day == dia))
    c.execute(replay_days.insert(), filas)
    _LEIDAS.pop(c.engine, None)
    siguen = {s for s, *_ in empresas_sim.seguidas(c, account)}
    simbolos = [f["symbol"] for f in filas]
    return dia, [s for s in simbolos if s in siguen], [s for s in simbolos if s not in siguen]
