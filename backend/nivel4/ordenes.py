"""Lo que sale hacia el intermediario: solo con una decisión que los controles aprobaron. Queda en el log central."""

from .. import central_log as log
from .. import tecnica


def enviar(c, account_id, intermediario, run_id, decision, ultimo, config, day, mode, reemplaza=None, lado=None):
    """El intermediario reserva y recibe la orden."""
    pedido, corte = decision["propuesta_original"], decision["corte"]
    orden = {"symbol": decision["instrumento"], "side": lado or ("COMPRA" if decision["accion"] == "COMPRAR" else "VENTA"),
             "kind": pedido["modalidad"], "limit_price": decision["precio_limite"],
             "qty": decision["cantidad_validada"], "lot_id": pedido.get("lote"), "reemplaza": reemplaza,
             "decision_id": decision["registro_id"], "autor": decision["estrategia"]["id"], "stamp": f"{corte[:10]} {corte[11:16]}", "precio_referencia": ultimo,
             "stop": pedido.get("stop"), "meta": pedido.get("meta"), "jugada": pedido.get("jugada"),
             "piso": decision["calculos"].get("precio_minimo"), "techo": decision["calculos"].get("precio_maximo")}
    decision["orden_id"] = intermediario.enviar(c, account_id, run_id, orden, config)
    _registrar(c, account_id, decision, day, mode, "ENVIADA", f"{orden['side']} {orden['kind']} {orden['qty']} a {orden['limit_price']}",
               {"orden": decision["orden_id"], **{k: orden[k] for k in ("side", "kind", "limit_price", "qty", "lot_id", "reemplaza")}})


def cancelar(c, account_id, intermediario, run_id, decision, orden, day, mode):
    """Cancela la orden pendiente y devuelve lo que le quedaba sin ejecutar."""
    corte = decision["corte"]
    restante = intermediario.cancelar(c, account_id, run_id, orden["id"], f"{corte[:10]} {corte[11:16]}", decision["motivo"])
    decision["orden_cancelada"] = orden["id"]
    _registrar(c, account_id, decision, day, mode, "CANCELADA",
               f"{orden['lado']} cancelada; quedaban {restante}" + (" para reemplazar" if decision["accion"] == "MODIFICAR" else ""),
               {"orden": orden["id"], "remanente": restante, "accion": decision["accion"]})
    return restante


def _registrar(c, account_id, decision, day, mode, resultado, motivo, detalle):
    log.record(c, account_id, day=day, mode=mode, level="4", component="nivel4", kind=log.ORDEN, cut=decision["corte"],
               symbol=decision["instrumento"], result=resultado, origin_id=decision["registro_id"], strategy=decision["estrategia"]["id"],
               strategy_version=decision["estrategia"]["version"], reason=motivo, detail=detalle,
               technique=tecnica.para_log(decision.get("tecnica")))
