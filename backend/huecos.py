"""Completa con Yahoo los tramos de la rueda en que este Broker no tomó precios (decisión 237).

Pasa si Broker estuvo apagado un rato o si la jornada empezó en otra PC, que guarda en su propia base. IOL no da precios de horas pasadas:
solo el del momento y uno por día. Yahoo da barras de 5 minutos, de 11:00 a 17:00 y con demora.

Es solo para el dibujo: lo traído va aparte (`imported_days`), se muestra donde falta y nunca encima de lo grabado con IOL. No cambia los
cortes guardados, ni lo que ven las técnicas, ni ejecuta órdenes: Broker no conocía esos precios cuando decidió."""

import time
from datetime import datetime

import requests
import sqlalchemy as sa

from . import historial
from .iol import mercado
from .simulation_inputs import APERTURA
from .store import imported_days, market_ticks

RETRASO = 25 * 60  # ESTIMADO, segundos: Yahoo informa Buenos Aires con demora; lo más nuevo puede estar incompleto
CADA = 30 * 60  # segundos entre dos pedidos de la misma empresa si siguen apareciendo huecos
PRIMERA = 11 * 60  # minuto de la primera barra de Yahoo
FINAL = historial.HASTA * 60 + RETRASO  # segundo del día desde el que Yahoo ya tiene todo lo que va a tener
_PEDIDOS = {}  # {(símbolo, día): (última barra que se pidió, momento)}: lo que Yahoo no tiene no se pide a cada rato
_ESPERAR = {"hasta": 0.0}  # si Yahoo no responde, no se insiste con las demás


def _traido(c, simbolo, dia):
    return c.execute(sa.select(imported_days.c.ticks, imported_days.c.fetched_at).where(
        imported_days.c.symbol == simbolo, imported_days.c.day == dia)).first()


def _barra_de_minuto(minuto):
    return (minuto - APERTURA) // 5


def pendientes(c, now):
    """[(símbolo, última barra que falta)] de las empresas con precio de hoy que tienen huecos que Yahoo podría completar."""
    dia, seg, t = now.date().isoformat(), mercado.segundo(now), market_ticks.c
    if now.weekday() >= 5:
        return []
    ultima = _barra_de_minuto(min(historial.HASTA, (seg - RETRASO) // 60))
    salida = []
    for simbolo in mercado.con_precio(c) if ultima >= _barra_de_minuto(PRIMERA) and mercado.hay_rueda(c, dia) else ():
        propias = {mercado.barra(s) for s in c.scalars(sa.select(t.second).where(t.symbol == simbolo, t.day == dia))}
        faltan = {*range(_barra_de_minuto(PRIMERA), ultima + 1)} - propias
        if not propias or not faltan:
            continue
        traido = _traido(c, simbolo, dia)
        faltan -= {mercado.barra(x[0]) for x in traido.ticks} if traido else set()
        pedida, cuando = _PEDIDOS.get((simbolo, dia), (-1, traido.fetched_at if traido else 0))
        inicio = now.timestamp() - seg
        if cuando - inicio < FINAL <= seg and (faltan or traido):  # terminada la rueda se pide una vez más, ya completa
            salida.append((simbolo, ultima))
        elif faltan and max(faltan) > pedida and now.timestamp() - cuando >= CADA:
            salida.append((simbolo, max(faltan)))
    return salida


def traer(db, simbolo, now):
    """Guarda lo que Yahoo tiene de hoy. Antes del final se corta en la última operación recibida: lo siguiente todavía no se sabe."""
    dia, limite = now.date().isoformat(), now.timestamp() - RETRASO
    filas = [f for f in historial.consultar(simbolo, "5m", "1d")
             if f["close"] and f["t"] + 300 <= limite and datetime.fromtimestamp(f["t"], mercado.ZONA).date() == now.date()]
    ticks = historial.por_dia(filas).get(dia)
    if not ticks:
        return
    if mercado.segundo(now) < FINAL:
        fin = mercado.segundo(datetime.fromtimestamp(max(f["t"] for f in filas), mercado.ZONA)) + 300
        ticks = [x for x in ticks if x[0] <= fin]
    with db.begin() as c:
        c.execute(imported_days.delete().where(imported_days.c.symbol == simbolo, imported_days.c.day == dia))
        c.execute(imported_days.insert().values(symbol=simbolo, day=dia, bars=historial._barras(ticks), ticks=ticks, fetched_at=int(now.timestamp())))


def uno(db, now):
    """Completa una sola empresa, si a alguna le falta. Devuelve su símbolo o None."""
    if time.monotonic() < _ESPERAR["hasta"]:
        return None
    with db.connect() as c:
        faltan = pendientes(c, now)
    if not faltan:
        return None
    simbolo, barra = faltan[0]
    try:
        traer(db, simbolo, now)
    except historial.SinDatos:
        pass
    except requests.RequestException as e:
        historial.logger.warning("Precios de hoy de %s: Yahoo no respondió (%s)", simbolo, historial._motivo(e))
        _ESPERAR["hasta"] = time.monotonic() + historial.REINTENTO
        return None
    _PEDIDOS[simbolo, now.date().isoformat()] = barra, now.timestamp()
    return simbolo


def para_el_dibujo(c, data, stamp):
    """El corte con `filled` en cada empresa a la que le falta un tramo que Yahoo tiene: {bars, curve}. Nada posterior al corte."""
    def completa(a):
        faltan = set(a.get("missing") or ())
        traido = _traido(c, a["symbol"], stamp[:10]) if faltan else None
        filas = [f for f in mercado.como_filas(traido.ticks) if f["second"] <= mercado.hasta_segundo(stamp)] if traido else []
        # un precio que no se parece al de IOL está en otra escala (un cambio de cantidad de acciones)
        if not filas or not a["prices"] or abs(filas[-1]["price"] / a["prices"][-1] - 1) > mercado.SALTO_DUDOSO:
            return a
        barras = sorted(faltan & {mercado.barra(f["second"]) for f in filas})
        curva = [p for p in mercado.recorrido_de(filas, stamp)[0] if mercado.barra(mercado.DESDE + round(p[0] * 300)) in barras]
        return {**a, "filled": {"bars": barras, "curve": curva}} if barras else a
    return {**data, "assets": [completa(a) for a in data["assets"]]} if data.get("assets") else data
