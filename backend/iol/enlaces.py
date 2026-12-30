"""Une lo que el titular compra o vende a mano en IOL con lo que Broker le había propuesto (decisión 150).

Broker no envía órdenes, así que toda operación de IOL es manual. Una compra cumple una propuesta si es de la misma empresa, posterior
a ella y la propuesta seguía viva: esperando su precio o ya dada por hecha y sin vender. Desde ahí el lote es uno solo: su plata ya
salió de la cuenta y no se vuelve a descontar. Si vende a mano ese lote, también se cierra acá. Lo que no se pueda atribuir con
seguridad queda como está; no se inventan ejecuciones ni precios (I-027, I-028, I-030, I-035 D)."""

import sqlalchemy as sa

from .. import central_log as log
from ..intermediario import simulado
from ..simulation_inputs import indice_barra
from ..store import iol_links, sim_lots, sim_orders


def sincronizar(c, account, run, portafolio, config):
    """Con la última lectura de IOL, antes de analizar el corte. Repetirla no duplica nada."""
    operaciones = [o for o in (portafolio or {}).get("operations") or [] if o["done"] and o["currency"] == "ARS" and o["price"]
                   and o["qty"] and o["qty"] == int(o["qty"])]
    operaciones.sort(key=lambda o: (o["stamp"], o["id"]))
    for o in operaciones:
        if o["side"] == "Compra":
            _compra(c, account, run, o, config)
    _ventas(c, account, run, portafolio or {}, [o for o in operaciones if o["side"] == "Venta"], config)


def _enlaces(c, run, *condiciones):
    return [dict(r) for r in c.execute(sa.select(iol_links).where(iol_links.c.run_id == run["id"], *condiciones).order_by(iol_links.c.id)).mappings()]


def _compra(c, account, run, o, config):
    quedan = int(o["qty"]) - sum(e["qty"] for e in _enlaces(c, run, iol_links.c.iol_id == o["id"]))
    if quedan <= 0:
        return
    propuestas = [dict(r) for r in c.execute(sa.select(sim_orders).where(
        sim_orders.c.run_id == run["id"], sim_orders.c.symbol == o["symbol"], sim_orders.c.side == "COMPRA",
        sim_orders.c.created_stamp < o["stamp"]).order_by(sim_orders.c.id)).mappings()]
    for p in propuestas:
        pendiente = p["qty"] - p["filled_qty"] if p["state"] in simulado.PENDIENTES and p["created_stamp"][:10] == o["stamp"][:10] else 0
        abiertas = c.scalar(sa.select(sim_lots.c.qty_remaining).where(sim_lots.c.id == p["lot_id"])) or 0 if p["lot_id"] else 0
        unidas = sum(e["qty"] - e["sold"] for e in _enlaces(c, run, iol_links.c.order_id == p["id"]))
        n = min(quedan, max(0, pendiente + abiertas - unidas))
        if not n:
            continue
        nuevas = max(0, n - max(0, abiertas - unidas))
        if nuevas:  # todavía esperaba su precio: se hizo de verdad, al precio de IOL
            simulado._ejecutar(c, account, run["id"], p, o["stamp"], indice_barra(o["stamp"]), nuevas, o["price"], config)
        c.execute(iol_links.insert().values(run_id=run["id"], order_id=p["id"], iol_id=o["id"], qty=n, sold=0, price=o["price"], stamp=o["stamp"]))
        _anotar(c, account, o, f"La compra de {n} {o['symbol']} hecha en IOL cumple la propuesta de las {p['created_stamp'][11:]}.",
                {"orden": p["id"], "operacion": o["id"], "cantidad": n})
        quedan -= n
        if not quedan:
            return


def _ventas(c, account, run, portafolio, ventas, config):
    """Una venta a mano ya se atribuyó a los lotes de IOL (`conciliacion.lotes_de`); acá se cierra lo que estaba unido a ellos."""
    posiciones = {p["symbol"]: p for p in portafolio.get("positions") or []}
    quedan = {x["id"]: x["cantidad"] for p in posiciones.values() for x in p["lots"]}
    for e in _enlaces(c, run):
        p = dict(c.execute(sa.select(sim_orders).where(sim_orders.c.id == e["order_id"])).mappings().first())
        posicion, clave = posiciones.get(p["symbol"]), "IOL-" + e["iol_id"]
        siguen = min(e["qty"], quedan.get(clave, 0))
        quedan[clave] = quedan.get(clave, 0) - siguen
        vendidas = e["qty"] - siguen - e["sold"]
        venta = next((v for v in reversed(ventas) if v["symbol"] == p["symbol"] and v["stamp"] >= e["stamp"]), None)
        if vendidas <= 0 or not venta or (posicion and posicion["state"] != "OK"):
            continue
        c.execute(iol_links.update().where(iol_links.c.id == e["id"]).values(sold=e["sold"] + vendidas))
        lote = c.execute(sa.select(sim_lots).where(sim_lots.c.id == p["lot_id"])).mappings().first()
        n = min(vendidas, lote["qty_remaining"])
        if not n:
            continue  # Broker ya la había dado por vendida
        for v in simulado.pendientes(c, run["id"], p["symbol"]):
            if v["side"] == "VENTA" and v["lot_id"] == lote["id"]:
                simulado.cancelar(c, account, run["id"], v["id"], venta["stamp"], "La vendiste a mano en IOL.")
        orden = simulado.enviar(c, account, run["id"], {"symbol": p["symbol"], "side": "VENTA", "kind": "INMEDIATA", "limit_price": None, "qty": n,
                                                        "lot_id": lote["id"], "stamp": venta["stamp"]}, config)
        fila = dict(c.execute(sa.select(sim_orders).where(sim_orders.c.id == orden)).mappings().first())
        simulado._ejecutar(c, account, run["id"], fila, venta["stamp"], indice_barra(venta["stamp"]), n, venta["price"], config)
        _anotar(c, account, venta, f"La venta de {n} {p['symbol']} hecha en IOL cierra la propuesta de las {p['created_stamp'][11:]}.",
                {"orden": p["id"], "operacion": venta["id"], "cantidad": n})


def _anotar(c, account, o, motivo, detalle):
    log.record(c, account, day=o["stamp"][:10], mode="real", level="T", component="iol", symbol=o["symbol"], kind="CONCILIACION",
               result="VINCULADA", reason=motivo, detail=detalle)


def en_espera(portafolio):
    """[(empresa, hora, unidades)] de las compras del titular que IOL todavía no ejecutó: su plata ya figura apartada."""
    return [(o["symbol"], o["stamp"], int(o["qty"])) for o in (portafolio or {}).get("operations") or []
            if o["side"] == "Compra" and o["state"] == "Pendiente" and not o["done"] and o["qty"]]


def de_mas(c, run, portafolio):
    """{orden de compra: cantidad y costo} de lo que el titular compró de más en IOL al cumplir esa propuesta y todavía tiene (150 b).
    Sigue siendo solo suyo; sirve para medir la ganancia mínima sobre todo lo que va a vender (decisión 254)."""
    lotes = {x["id"]: x for p in (portafolio or {}).get("positions") or [] if p["state"] == "OK" for x in p["lots"]}
    unidas, orden = {}, {}
    for e in _enlaces(c, run):
        clave, quedan = "IOL-" + e["iol_id"], e["qty"] - e["sold"]
        unidas[clave] = unidas.get(clave, 0) + quedan
        if quedan:
            orden[clave] = e["order_id"]
    salida = {}
    for clave, order_id in orden.items():
        lote = lotes.get(clave)
        n = lote["cantidad"] - unidas[clave] if lote else 0
        if n > 0:
            previo = salida.setdefault(str(order_id), {"cantidad": 0, "costo": 0})
            previo["cantidad"] += n
            previo["costo"] += round(lote["costo"] * n / lote["cantidad"])
    return salida


def autores(c, run):
    """{lote de IOL: el autor de la propuesta que cumplió} (decisión 269). Lo comprado por cuenta del titular no figura."""
    enlazadas = _enlaces(c, run) if run else []
    de = simulado.autores(c, [e["order_id"] for e in enlazadas])
    return {"IOL-" + e["iol_id"]: de[e["order_id"]] for e in enlazadas if e["order_id"] in de}


def salidas(c, run):
    """{lote de IOL: stop, meta y jugada de la propuesta que cumplió}, para que la opinión de venta sea la misma que con el lote de Broker."""
    salida = {}
    for e in _enlaces(c, run) if run else []:
        p = c.execute(sa.select(sim_orders).where(sim_orders.c.id == e["order_id"])).mappings().first()
        if p["stop_price"] is not None:
            salida["IOL-" + e["iol_id"]] = {"stop": p["stop_price"], "meta": p["target_price"], "jugada": p["play"], "comprada": e["qty"], "entrada": e["price"]}
    return salida
