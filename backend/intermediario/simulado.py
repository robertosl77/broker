"""Intermediario simulado (decisión 68).

Modela lo que dicen las bases: una orden de compra con ejecución confirmada origina un lote; las órdenes
programadas pueden no ejecutarse nunca y quedar pendientes; compras y ventas del mismo instrumento coexisten;
las ejecuciones pueden ser parciales y llegar en barras distintas; las compras pendientes reservan saldo y las
ventas pendientes reservan unidades del lote; al cierre lo pendiente vence. Importes en centavos.

Ejecución sobre la curva de barras de 5 minutos del escenario: una orden enviada en la barra i se evalúa
desde la barra i+1 (no se ejecuta a precios ya vistos). Inmediata: al precio de la primera barra siguiente
(con un piso, si el usuario no permite vender en pérdida: decisión 199).
Programada: cuando una barra cierra en el límite o mejor (compra <= límite, venta >= límite), a ese precio de
barra. Que una barra toque el límite no garantiza ejecución completa: se ejecuta como máximo una parte del
volumen de la barra (parámetro). No se rellenan barras faltantes.

Minuto a minuto (decisión 261): con precios reales, si se decide o se cumple cada 1 o 2 minutos, cada empresa trae además `minutes`,
los precios de cada minuto, y las órdenes se recorren con ellos (`_por_minuto`). La parte del volumen sigue siendo por barra de 5.

Al subir (`AL_SUBIR`, decisión 191; la usa Elder): una compra que espera por encima del precio actual. Se cumple cuando una barra
alcanza ese precio; si lo saltó, al más bajo de esa barra. Desde ahí lo que falte se compra al precio de cada barra.

Una compra no se cumple si el precio pasa el máximo del nivel 4 sobre el que tenía al decidirse: se cancela lo que falte (decisión 298).

Cancelación y reemplazo (I-029, decisión 106): el simulador confirma la cancelación en el acto. Las ejecuciones
hasta el corte ya se aplicaron al empezarlo (`procesar`), así que lo que queda es el remanente real. Un
reemplazo es una orden nueva por ese remanente, vinculada a la que cancela."""

import sqlalchemy as sa

from .. import central_log as log
from .. import costos
from ..nivel4 import limites
from ..simulation_inputs import APERTURA, indice_barra, minutos
from ..store import (
    central_log,
    iol_links,
    sim_fills,
    sim_lots,
    sim_orders,
    sim_replacements,
    sim_runs,
)

PENDIENTES = ("PENDIENTE", "PARCIAL")
AL_SUBIR = "AL_SUBIR"  # compra que se activa si el precio sube hasta ahí
SALDO_REAL, EN_ESPERA, COSTOS_REALES, DE_MAS = "iol.saldo", "iol.en_espera", "iol.costos", "iol.de_mas"  # solo en memoria, durante el corte: no son parámetros


def _filas(c, query):
    return [dict(r) for r in c.execute(query).mappings()]


def con_saldo_real(config, data):
    """La configuración del corte. Si `data` trae el saldo de IOL, las compras se calculan con él y no con el capital de Parámetros."""
    return {**config, SALDO_REAL: data["iol_cash"], EN_ESPERA: data.get("iol_waiting") or [], COSTOS_REALES: data.get("iol_costs") or {},
            DE_MAS: data.get("iol_extra") or {}} if (data or {}).get("iol_cash") is not None else config


def cubierto(c, run_id, config):
    """(costo de lotes, reserva de compras) que el titular ya pagó o apartó en IOL al hacer a mano lo propuesto (decisión 150): esa
    plata ya no está en su saldo y no se descuenta otra vez."""
    unidas = dict(c.execute(sa.select(iol_links.c.order_id, sa.func.sum(iol_links.c.qty - iol_links.c.sold)).where(iol_links.c.run_id == run_id)
                            .group_by(iol_links.c.order_id)).all())
    lotes = sum(round(x["cost_remaining"] * min(unidas.get(x["order_id"], 0), x["qty_remaining"]) / x["qty_remaining"])
                for x in _filas(c, sa.select(sim_lots).where(sim_lots.c.run_id == run_id, sim_lots.c.qty_remaining > 0)))
    reserva, espera = 0, [list(x) for x in config.get(EN_ESPERA) or []]
    for o in pendientes(c, run_id):
        if o["side"] != "COMPRA":
            continue
        restante = falta = o["qty"] - o["filled_qty"]
        for x in espera:
            if x[0] == o["symbol"] and x[1] > o["created_stamp"]:
                n = min(falta, x[2])
                x[2] -= n
                falta -= n
        reserva += round(o["reserved"] * (restante - falta) / restante) if restante else 0
    return lotes, reserva


def _reservado(c, run_id):
    return c.scalar(sa.select(sa.func.coalesce(sa.func.sum(sim_orders.c.reserved), 0)).where(
        sim_orders.c.run_id == run_id, sim_orders.c.side == "COMPRA", sim_orders.c.state.in_(PENDIENTES))) or 0


def saldo(c, run_id, config):
    """(efectivo, reservado, disponible). Efectivo = capital + ventas - compras - costos.
    Con el saldo de IOL (decisión 149) es ese saldo menos el costo de las compras propuestas que siguen abiertas: en IOL no se
    hicieron, así que esa plata figura todavía como libre."""
    if SALDO_REAL in config:
        abiertos = c.scalar(sa.select(sa.func.coalesce(sa.func.sum(sim_lots.c.cost_remaining), 0)).where(
            sim_lots.c.run_id == run_id, sim_lots.c.qty_remaining > 0)) or 0
        lotes, reserva = cubierto(c, run_id, config)
        efectivo, reservado = config[SALDO_REAL] - abiertos + lotes, _reservado(c, run_id) - reserva
        return efectivo, reservado, max(0, efectivo - reservado)
    efectivo = config["simulador.capital_inicial"]
    for f in c.execute(sa.select(sim_fills).where(sim_fills.c.run_id == run_id)).mappings():
        monto = f["price"] * f["qty"]
        efectivo += (monto - f["fee"]) if f["side"] == "VENTA" else -(monto + f["fee"])
    reservado = _reservado(c, run_id)
    return efectivo, reservado, efectivo - reservado


def patrimonio(c, run_id, config):
    """El efectivo más lo que costaron las acciones sin vender."""
    return saldo(c, run_id, config)[0] + (c.scalar(sa.select(sa.func.sum(sim_lots.c.cost_remaining)).where(
        sim_lots.c.run_id == run_id, sim_lots.c.qty_remaining > 0)) or 0)


def vendio_hoy(c, run_id, symbol, dia):
    """Si ese día ya se vendió algo de la empresa."""
    return c.scalar(sa.select(sim_fills.c.id).join(sim_orders, sim_orders.c.id == sim_fills.c.order_id).where(
        sim_fills.c.run_id == run_id, sim_orders.c.symbol == symbol, sim_fills.c.side == "VENTA", sim_fills.c.stamp >= dia).limit(1)) is not None


def tope_por_empresa(c, run_id, symbol, config, empresas):
    """(máximo que puede haber puesto en una empresa, lo que ya hay) en centavos, al costo (decisión 207): partes iguales entre las
    empresas que se siguen, así que cambia solo al agregar o archivar una. Al costo, una acción que cae no libera plata para comprar
    más de ella. Una venta pendiente no resta hasta que se ejecuta (I-035 E). En Real cuentan las acciones que hay en IOL, y de lo
    propuesto solo lo que el titular no compró."""
    total, puesto = patrimonio(c, run_id, config), 0
    unidas = {}
    if SALDO_REAL in config:
        reales = config.get(COSTOS_REALES) or {}
        total, puesto = config[SALDO_REAL] + sum(reales.values()), reales.get(symbol, 0)
        unidas = dict(c.execute(sa.select(iol_links.c.order_id, sa.func.sum(iol_links.c.qty - iol_links.c.sold)).where(iol_links.c.run_id == run_id)
                                .group_by(iol_links.c.order_id)).all())
    for x in _filas(c, sa.select(sim_lots).where(sim_lots.c.run_id == run_id, sim_lots.c.symbol == symbol, sim_lots.c.qty_remaining > 0)):
        falta = x["qty_remaining"] - min(unidas.get(x["order_id"], 0), x["qty_remaining"])
        puesto += round(x["cost_remaining"] * falta / x["qty_remaining"])
    return max(0, total) // max(1, empresas), puesto


def resultado_del_mes(c, run_id, dia):
    """Lo ganado o perdido con lo vendido en el mes de ese día, ya con comisiones."""
    compras = dict(c.execute(sa.select(sim_fills.c.order_id, sa.func.sum(sim_fills.c.price * sim_fills.c.qty + sim_fills.c.fee) * 1.0
                                       / sa.func.sum(sim_fills.c.qty)).where(sim_fills.c.run_id == run_id, sim_fills.c.side == "COMPRA")
                             .group_by(sim_fills.c.order_id)).all())
    ventas = c.execute(sa.select(sim_lots.c.order_id, sim_fills.c.price, sim_fills.c.qty, sim_fills.c.fee)
                       .join(sim_orders, sim_orders.c.id == sim_fills.c.order_id).join(sim_lots, sim_lots.c.id == sim_orders.c.lot_id)
                       .where(sim_fills.c.run_id == run_id, sim_fills.c.side == "VENTA", sim_fills.c.stamp >= dia[:7], sim_fills.c.stamp <= f"{dia} 24"))
    return round(sum(p * q - f - compras[o] * q for o, p, q, f in ventas))


def perdido_del_dia_empresa(c, run_id, symbol, dia):
    """Centavos que suman las ventas en pérdida confirmadas de la empresa ese día, sin restarles lo ganado (decisión 299), incluidos los costos de entrada/salida y parciales.
    Se reconstruye el costo residual por orden de compra en el orden de ejecución, también para ruedas anteriores
    y datos legados. Una venta sin costo verificable deja el dato desconocido (None)."""
    filas = c.execute(sa.select(sim_fills.c.side, sim_fills.c.order_id, sim_orders.c.lot_id,
                               sim_fills.c.qty, sim_fills.c.price, sim_fills.c.fee, sim_fills.c.stamp)
                      .join(sim_orders, sim_orders.c.id == sim_fills.c.order_id)
                      .where(sim_fills.c.run_id == run_id, sim_orders.c.symbol == symbol,
                             sim_fills.c.stamp < f"{dia} 24").order_by(sim_fills.c.id)).mappings()
    compras = {r["id"]: r["order_id"] for r in _filas(c, sa.select(sim_lots.c.id, sim_lots.c.order_id)
                                                        .where(sim_lots.c.run_id == run_id, sim_lots.c.symbol == symbol))}
    costos, perdido = {}, 0
    for f in filas:
        monto, cantidad = f["price"] * f["qty"], f["qty"]
        if f["side"] == "COMPRA":
            q, costo = costos.get(f["order_id"], (0, 0))
            costos[f["order_id"]] = q + cantidad, costo + monto + f["fee"]
        else:
            orden_compra = compras.get(f["lot_id"])
            q, costo = costos.get(orden_compra, (0, 0))
            if q < cantidad or not q:
                return None
            quitar = round(costo * cantidad / q)
            costos[orden_compra] = q - cantidad, costo - quitar
            if f["stamp"][:10] == dia:
                perdido += max(0, quitar + f["fee"] - monto)
    return perdido


def pendientes(c, run_id, symbol=None):
    q = sa.select(sim_orders).where(sim_orders.c.run_id == run_id, sim_orders.c.state.in_(PENDIENTES))
    if symbol:
        q = q.where(sim_orders.c.symbol == symbol)
    return _filas(c, q.order_by(sim_orders.c.id))


def autores(c, ordenes):
    """{orden: el autor que la decidió} (decisión 269). Las anteriores a esa decisión no lo guardaban: se toma del registro de la
    decisión que las originó. Sin dato no figura: una operación hecha a mano en IOL no se atribuye a nadie (I-039)."""
    o = sim_orders.c
    return {i: autor or registrado for i, autor, registrado in c.execute(
        sa.select(o.id, o.strategy, central_log.c.strategy).outerjoin(central_log, central_log.c.id == o.decision_id).where(o.id.in_(ordenes)))
        if autor or registrado}


def autores_de_lotes(c, run_id):
    """{(empresa, autor o None)} de lo que esa rueda tiene sin vender."""
    lotes = c.execute(sa.select(sim_lots.c.symbol, sim_lots.c.order_id).where(sim_lots.c.run_id == run_id, sim_lots.c.qty_remaining > 0)).all()
    de = autores(c, [o for _, o in lotes])
    return {(s, de.get(o)) for s, o in lotes}


def retirar_compras(c, account_id, run_id, stamp, vigente, motivo):
    """Cancela las compras pendientes que decidió un autor que no es el vigente (decisión 269). Lo que ya se compró queda. Devuelve
    {orden: como estaba}."""
    compras = [o for o in pendientes(c, run_id) if o["side"] == "COMPRA"]
    de = autores(c, [o["id"] for o in compras]) if compras else {}
    ajenas = {o["id"]: o for o in compras if de.get(o["id"], vigente) != vigente}
    for i in ajenas:
        cancelar(c, account_id, run_id, i, stamp, motivo)
    if ajenas:
        c.execute(sim_orders.update().where(sim_orders.c.id.in_(ajenas)).values(switched=1))
    return ajenas


def en_curso(c, ruedas):
    """{empresa} con un lote abierto o una orden pendiente en alguna de esas ruedas (ids o consulta de ids)."""
    return {s for t, estados in ((sim_lots, ("ABIERTO", "PARCIALMENTE_VENDIDO")), (sim_orders, PENDIENTES))
            for s in c.scalars(sa.select(t.c.symbol).where(t.c.run_id.in_(ruedas), t.c.state.in_(estados)))}


def cartera(c, run_id, symbol, config, mercado_abierto):
    """Lo que el nivel 3 necesita saber: saldo disponible, lotes con unidades libres y órdenes pendientes."""
    _, _, disponible = saldo(c, run_id, config)
    lotes = []
    for lot in _filas(c, sa.select(sim_lots).where(sim_lots.c.run_id == run_id, sim_lots.c.symbol == symbol,
                                                    sim_lots.c.qty_remaining > 0).order_by(sim_lots.c.id)):
        reservadas = c.scalar(sa.select(sa.func.coalesce(sa.func.sum(sim_orders.c.qty - sim_orders.c.filled_qty), 0)).where(
            sim_orders.c.lot_id == lot["id"], sim_orders.c.side == "VENTA", sim_orders.c.state.in_(PENDIENTES))) or 0
        libres = lot["qty_remaining"] - reservadas
        if libres > 0:
            lotes.append({"id": lot["id"], "cantidad": libres,
                          "costo": round(lot["cost_remaining"] * libres / lot["qty_remaining"]),
                          "abierto": lot["opened_stamp"],  # para el costo de venta intradiaria (decisión 102)
                          **_autor(c, lot), **_salida(c, lot), **_de_mas(lot, libres, config)})
    return {"saldo_disponible": disponible, "lotes": lotes, "mercado_abierto": mercado_abierto,
            "ordenes_pendientes": [_pendiente(c, o, config) for o in pendientes(c, run_id, symbol)]}


def _autor(c, lot):
    autor = autores(c, [lot["order_id"]]).get(lot["order_id"])
    return {"autor": autor} if autor else {}


def _salida(c, lot):
    """Lo que hace falta para las ventas obligadas y para vender por mitades (decisión 127). Vacío si se compró sin stop
    guardado: las demás estrategias ven el lote como siempre."""
    if lot["stop_price"] is None:
        return {}
    compras = c.execute(sa.select(sim_fills.c.price, sim_fills.c.qty).where(sim_fills.c.order_id == lot["order_id"])).all()
    return {"stop": lot["stop_price"], "comprada": lot["qty"], "restante": lot["qty_remaining"],
            "meta": lot["target_price"], "jugada": lot["play"],
            "entrada": round(sum(p * q for p, q in compras) / sum(q for _, q in compras))}


def _de_mas(lot, cantidad, config):
    """Lo que el titular compró de más en IOL junto con este lote (decisión 254), en proporción a las unidades que se miran."""
    extra = (config.get(DE_MAS) or {}).get(str(lot["order_id"]))
    n = round(extra["cantidad"] * cantidad / lot["qty_remaining"]) if extra else 0
    return {"de_mas": {"cantidad": n, "costo": round(extra["costo"] * n / extra["cantidad"])}} if n else {}


def _pendiente(c, o, config):
    """Una orden pendiente como la ve el nivel 3. Para revisarla (decisión 106) hace falta también lo que tiene
    reservado: el saldo de una compra y el lote (con su costo) de una venta."""
    restante = o["qty"] - o["filled_qty"]
    fila = {"id": o["id"], "lado": o["side"], "tipo": o["kind"], "cantidad": restante, "limite": None if o["kind"] == "INMEDIATA" else o["limit_price"],
            "reservado": o["reserved"], "enviada": o["created_stamp"], "lote": None}
    if o["kind"] == AL_SUBIR:
        fila["ejecutada"] = o["filled_qty"]
    if o["side"] == "VENTA" and o["lot_id"] is not None:
        lot = c.execute(sa.select(sim_lots).where(sim_lots.c.id == o["lot_id"])).mappings().first()
        if lot and lot["qty_remaining"] > 0:
            cant = min(restante, lot["qty_remaining"])
            fila["lote"] = {"id": lot["id"], "cantidad": cant, "abierto": lot["opened_stamp"],
                            "costo": round(lot["cost_remaining"] * cant / lot["qty_remaining"]), **_autor(c, lot), **_salida(c, lot), **_de_mas(lot, cant, config)}
    return fila


def cancelar(c, account_id, run_id, order_id, stamp, motivo):
    """Cancela una orden pendiente y libera lo reservado. Devuelve la cantidad que quedaba sin ejecutar (0 si ya
    no estaba pendiente: nada que cancelar ni que reemplazar)."""
    order = c.execute(sa.select(sim_orders).where(sim_orders.c.id == order_id, sim_orders.c.run_id == run_id)).mappings().first()
    if not order or order["state"] not in PENDIENTES:
        return 0
    restante = order["qty"] - order["filled_qty"]
    c.execute(sim_orders.update().where(sim_orders.c.id == order_id).values(state="CANCELADA", reserved=0))
    _evento(c, account_id, dict(order), stamp, "ORDEN", "CANCELADA",
            f"Cancelada con {order['filled_qty']} de {order['qty']} ejecutadas: {motivo}",
            {"orden": order_id, "ejecutada": order["filled_qty"], "cantidad": order["qty"], "remanente": restante})
    return restante


def enviar(c, account_id, run_id, orden, config):
    """orden: {symbol, side COMPRA|VENTA, kind INMEDIATA|PROGRAMADA, limit_price, qty, lot_id, decision_id,
    stamp, precio_referencia}. Reserva saldo (compra) y devuelve el id. Los controles previos son del nivel 4."""
    reservado = 0
    if orden["side"] == "COMPRA":
        precio = orden["limit_price"] if orden["limit_price"] is not None else orden["precio_referencia"]
        reservado = precio * orden["qty"] + costos.costo(precio * orden["qty"], config["nivel3.comision_compra_pct"])
    idx = indice_barra(orden["stamp"])
    result = c.execute(sim_orders.insert().values(
        run_id=run_id, account_id=account_id, symbol=orden["symbol"], side=orden["side"], kind=orden["kind"],
        limit_price=orden["limit_price"] if orden["kind"] in ("PROGRAMADA", AL_SUBIR) else orden.get("piso"), qty=orden["qty"],
        filled_qty=0, reserved=reservado, state="PENDIENTE", lot_id=orden.get("lot_id"),
        decision_id=orden.get("decision_id"), stop_price=orden.get("stop"),
        target_price=orden.get("meta"), play=orden.get("jugada"), strategy=orden.get("autor"),
        agreed_price=precio if orden["side"] == "COMPRA" else None, created_stamp=orden["stamp"], created_index=idx, processed_index=idx))
    nueva = result.inserted_primary_key[0]
    if orden.get("reemplaza"):
        c.execute(sim_replacements.insert().values(run_id=run_id, order_id=nueva, replaces_id=orden["reemplaza"],
                                                   stamp=orden["stamp"]))
    return nueva


def _evento(c, account_id, order, stamp, kind, result, reason, detail):
    # con precios de IOL (decisión 135) la orden también es simulada: el modo dice de dónde salen los precios
    origen = c.scalar(sa.select(sim_runs.c.source).where(sim_runs.c.id == order["run_id"]))
    log.record(c, account_id, day=stamp[:10], mode="real" if origen == "iol" else "simulacion", level="T", component="intermediario_simulado",
               cut=f"{stamp[:10]}T{stamp[11:16]}:00-03:00", symbol=order["symbol"], kind=kind, result=result,
               reason=reason, origin_id=order["decision_id"], detail=detail,
               technique=c.scalar(sa.select(central_log.c.technique).where(central_log.c.id == order["decision_id"])) if order["decision_id"] else None)


def procesar(c, account_id, run_id, stamp, assets, config):
    """Ejecuta lo que el mercado permitió desde el último corte. assets: {symbol: empresa del corte}.

    Una orden programada se cumple si el precio tocó su límite. Se mira el mínimo o el máximo de la barra
    (`lows`, `highs`, decisiones 139 y 174), con precios de IOL y en la simulación."""
    hasta = indice_barra(stamp)
    ordenes = [o for o in pendientes(c, run_id) if o["symbol"] in assets]
    if not ordenes:
        return
    if any("minutes" in a for a in assets.values()):
        _por_minuto(c, account_id, run_id, stamp, assets, config, ordenes)
        return
    desde = min(o["processed_index"] for o in ordenes) + 1
    # Primero la barra, luego la orden: un resultado futuro no financia una pérdida anterior.
    for i in range(desde, hasta + 1):
        m = APERTURA + 5 * i
        hora = f"{stamp[:10]} {m // 60:02d}:{m % 60:02d}"
        for order in ordenes:
            a = assets[order["symbol"]]
            precios, volumenes = a["prices"], a["volume"]
            if i <= order["processed_index"] or i >= len(precios) or i in (a.get("missing") or ()) or not precios[i]:
                continue
            bajo, alto = (a.get("lows") or precios)[i] or precios[i], (a.get("highs") or precios)[i] or precios[i]
            _intentar(c, account_id, run_id, order, hora, i, precios[i], bajo, alto,
                      lambda v=volumenes, i=i: _cuota(v[i] if i < len(v) else 0, config), config)
    for order in ordenes:
        c.execute(sim_orders.update().where(sim_orders.c.id == order["id"]).values(processed_index=max(order["processed_index"], hasta)))


def _cuota(volumen, config):
    return int((volumen or 0) * config["simulador.participacion_volumen_pct"] / 100)


def _intentar(c, account_id, run_id, order, hora, barra, precio, bajo, alto, cuota, config):
    """Ejecuta lo que esa barra o ese minuto permite de una orden. `cuota`: función con lo máximo que deja el volumen."""
    restante = order["qty"] - order["filled_qty"]
    if restante <= 0 or order["state"] not in PENDIENTES:
        return
    if order["kind"] == "PROGRAMADA":
        ok = bajo <= order["limit_price"] if order["side"] == "COMPRA" else alto >= order["limit_price"]
        if not ok:
            return
    elif order["kind"] == AL_SUBIR and order["filled_qty"] == 0:
        if alto < order["limit_price"]:
            return
        precio = max(order["limit_price"], bajo)
    elif order["kind"] == "INMEDIATA" and order["limit_price"] and precio < order["limit_price"]:
        return
    if order["side"] == "COMPRA" and order["kind"] != "PROGRAMADA":  # la programada nunca paga más que su límite
        motivo = limites.compra_encarecida(precio, order["agreed_price"] or order["limit_price"], config)
        if motivo:  # aunque en esa barra no haya volumen: el precio ya se fue
            cancelar(c, account_id, run_id, order["id"], hora, motivo + ".")
            c.execute(sim_orders.update().where(sim_orders.c.id == order["id"]).values(cancel_reason=f"{hora[11:]}: {motivo}"))
            order.update(state="CANCELADA", reserved=0)
            return
    cantidad = min(restante, cuota())
    if order["kind"] == AL_SUBIR and precio > order["limit_price"]:
        libre = saldo(c, run_id, config)[2] + order["reserved"]
        cantidad = min(cantidad, int(libre // (precio * (1 + config["nivel3.comision_compra_pct"] / 100))))
    if cantidad <= 0:
        return
    if order["kind"] == "PROGRAMADA":
        precio = order["limit_price"]
    if order["side"] == "VENTA" and not _venta_autorizada(c, account_id, run_id, order, hora, barra, cantidad, precio, config):
        return
    _ejecutar(c, account_id, run_id, order, hora, barra, cantidad, precio, config)
    order["filled_qty"] += cantidad


def hasta_el_minuto(a, n):
    """La empresa con lo que se sabía `n` minutos después de la apertura. Sin precios por minuto queda igual."""
    if "minutes" not in a:
        return a
    a = {k: v for k, v in a.items() if k not in ("last", "recent_lows")}
    a["minutes"] = m = {k: v[:n + 1] for k, v in a["minutes"].items()}
    if n % 5 and (ultimo := next((p for p in reversed(m["prices"]) if p), None)):
        # en la hora justa de una barra vale su cierre, como siempre: las decisiones de esos cortes no cambian
        a["last"] = ultimo
        a["recent_lows"] = [[i, m["lows"][i]] for i in range(n // 5 * 5 + 1, len(m["lows"])) if m["lows"][i]]
    return a


def _hora(stamp, n):
    m = APERTURA + n
    return f"{stamp[:10]} {m // 60:02d}:{m % 60:02d}"


def _por_minuto(c, account_id, run_id, stamp, assets, config, ordenes):
    """Como `procesar`, pero minuto a minuto. Una orden se mira desde el minuto siguiente a aquel en que se envió."""
    hasta = minutos(stamp) - APERTURA
    enviada = {o["id"]: minutos(o["created_stamp"]) - APERTURA if o["created_stamp"][:10] == stamp[:10] else 0 for o in ordenes}
    visto = {o["id"]: max(enviada[o["id"]], 5 * o["processed_index"], o["processed_minute"] or 0) for o in ordenes}
    for n in range(min(visto.values()) + 1, hasta + 1):
        for order in ordenes:
            m = assets[order["symbol"]].get("minutes")
            if not m or n <= visto[order["id"]] or n >= len(m["prices"]) or not m["prices"][n]:
                continue
            bajo, alto = m["lows"][n], m["highs"][n]
            # el mínimo o máximo del día que IOL informa sin decir a qué hora fue: solo si la orden ya estaba en la consulta anterior
            for precio, desde in m["unseen"][n] or ():
                if desde > enviada[order["id"]]:
                    bajo, alto = min(bajo, precio), max(alto, precio)
            # la parte del volumen es por barra de 5 minutos: lo operado en ella desde que se envió, menos lo que ya consiguió
            primero = max((n - 1) // 5 * 5, enviada[order["id"]]) + 1

            def cuota(order=order, m=m, n=n, primero=primero):
                ya = c.scalar(sa.select(sa.func.coalesce(sa.func.sum(sim_fills.c.qty), 0)).where(
                    sim_fills.c.order_id == order["id"], sim_fills.c.stamp >= _hora(stamp, primero)))
                return _cuota(sum(m["volume"][primero:n + 1]), config) - ya
            _intentar(c, account_id, run_id, order, _hora(stamp, n), n // 5, m["prices"][n], bajo, alto, cuota, config)
    for order in ordenes:
        c.execute(sim_orders.update().where(sim_orders.c.id == order["id"]).values(
            processed_index=max(order["processed_index"], hasta // 5), processed_minute=max(visto[order["id"]], hasta)))


def _venta_autorizada(c, account_id, run_id, order, stamp, bar, cantidad, precio, config):
    """Revalida al precio/cantidad/fee efectivo, antes de tocar el lote. La rueda está bloqueada por cuenta."""
    if limites.CLAVE_PERDIDA not in config:
        return True  # compatibilidad con reproducciones/configuraciones antiguas
    lot = c.execute(sa.select(sim_lots).where(sim_lots.c.id == order["lot_id"])).mappings().first()
    if not lot or lot["qty_remaining"] < cantidad:
        return False
    costo = round(lot["cost_remaining"] * cantidad / lot["qty_remaining"])
    neto = precio * cantidad - costos.costo(precio * cantidad, _pct(c, order, stamp, config)) - costo
    perdido = perdido_del_dia_empresa(c, run_id, order["symbol"], stamp[:10])
    if limites.perdida_autorizada(perdido, neto, config):
        return True
    _evento(c, account_id, order, stamp, "ORDEN", "VETADA",
            "Ejecución retenida por delta de pérdida diaria de la empresa.",
            {"orden": order["id"], "barra": bar, "perdido_empresa_dia": perdido, "neto_esperado": neto,
             "delta_perdida_diaria_empresa": limites.limite_perdida(config)})
    return False


def _pct(c, order, stamp, config):
    """Porcentaje de costo. La venta de un lote comprado en la misma rueda es intradiaria: IOL bonifica la
    comisión (decisión 102). En la simulación un lote sale de una sola compra, así que la cantidad vendida
    nunca supera la comprada. Sin costo intradiario definido rige el de venta común."""
    if order["side"] == "COMPRA":
        return config["nivel3.comision_compra_pct"]
    intradia = config.get("nivel3.comision_venta_intradia_pct")
    if order["lot_id"] is not None and intradia is not None:
        abierto = c.execute(sa.select(sim_lots.c.opened_stamp).where(sim_lots.c.id == order["lot_id"])).scalar()
        if abierto and abierto[:10] == stamp[:10]:
            return intradia
    return config["nivel3.comision_venta_pct"]


def _ejecutar(c, account_id, run_id, order, stamp, bar, cantidad, precio, config):
    monto = precio * cantidad
    fee = costos.costo(monto, _pct(c, order, stamp, config))
    c.execute(sim_fills.insert().values(run_id=run_id, order_id=order["id"], stamp=stamp, bar=bar,
                                        side=order["side"], qty=cantidad, price=precio, fee=fee))
    llena = order["filled_qty"] + cantidad >= order["qty"]
    estado = "EJECUTADA" if llena else "PARCIAL"
    lot_id = order["lot_id"]
    if order["side"] == "COMPRA":
        costo = monto + fee
        if lot_id is None:  # una orden de compra con ejecución confirmada = un lote
            lot_id = c.execute(sim_lots.insert().values(
                run_id=run_id, symbol=order["symbol"], qty=cantidad, qty_remaining=cantidad, cost_remaining=costo,
                state="ABIERTO", order_id=order["id"], opened_stamp=stamp, stop_price=order["stop_price"],
                target_price=order["target_price"], play=order["play"])).inserted_primary_key[0]
        else:
            c.execute(sim_lots.update().where(sim_lots.c.id == lot_id).values(
                qty=sim_lots.c.qty + cantidad, qty_remaining=sim_lots.c.qty_remaining + cantidad,
                cost_remaining=sim_lots.c.cost_remaining + costo))
        reservado = 0 if llena else max(0, order["reserved"] - costo)
        order["reserved"] = reservado
        detalle_lote = {"lote": lot_id}
    else:
        lot = c.execute(sa.select(sim_lots).where(sim_lots.c.id == lot_id)).mappings().first()
        quitar = round(lot["cost_remaining"] * cantidad / lot["qty_remaining"])
        resto = lot["qty_remaining"] - cantidad
        c.execute(sim_lots.update().where(sim_lots.c.id == lot_id).values(
            qty_remaining=resto, cost_remaining=lot["cost_remaining"] - quitar,
            state="CERRADO" if resto == 0 else "PARCIALMENTE_VENDIDO"))
        reservado = 0
        detalle_lote = {"lote": lot_id, "resultado_neto": monto - fee - quitar}
    c.execute(sim_orders.update().where(sim_orders.c.id == order["id"]).values(
        filled_qty=sim_orders.c.filled_qty + cantidad, state=estado, lot_id=lot_id, reserved=reservado))
    order["lot_id"] = lot_id
    _evento(c, account_id, order, stamp, "EJECUCION", estado,
            f"{order['side']} {cantidad} de {order['qty']} a {precio} (costo {fee})",
            {"orden": order["id"], "cantidad": cantidad, "precio": precio, "costo": fee, "barra": bar, **detalle_lote})


def cerrar_rueda(c, account_id, run_id, stamp):
    """Al cierre lo pendiente vence (se libera lo reservado). Lo ya ejecutado se conserva."""
    for order in pendientes(c, run_id):
        c.execute(sim_orders.update().where(sim_orders.c.id == order["id"]).values(state="VENCIDA", reserved=0))
        _evento(c, account_id, order, stamp, "ORDEN", "VENCIDA",
                f"Venció al cierre sin ejecutarse por completo ({order['filled_qty']} de {order['qty']})",
                {"orden": order["id"], "ejecutada": order["filled_qty"], "cantidad": order["qty"]})


def resumen(c, run_id, config):
    efectivo, reservado, disponible = saldo(c, run_id, config)
    return {"efectivo": efectivo, "reservado": reservado, "disponible": disponible,
            "lotes": _filas(c, sa.select(sim_lots).where(sim_lots.c.run_id == run_id).order_by(sim_lots.c.id)),
            "ordenes": _filas(c, sa.select(sim_orders).where(sim_orders.c.run_id == run_id).order_by(sim_orders.c.id))}
