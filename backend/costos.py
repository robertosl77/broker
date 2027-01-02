"""Cuentas de dinero compartidas: comisiones, resultado de una venta y cuántas acciones alcanzan. Importes en centavos.

Solo calcula: no aprueba ni frena nada. Los límites están en `nivel4/limites.py`."""

from math import ceil


def pesos(centavos):
    """Importe legible para los motivos: 122500 → «$ 1.225,00» (se muestran tal cual en el panel)."""
    entero, resto = divmod(round(centavos), 100)
    return "$ " + f"{entero:,}".replace(",", ".") + f",{resto:02d}"


def costo(monto, pct):
    return round(monto * pct / 100)


def neto_venta(lote, cantidad, precio, config, dia):
    """(neto, costo del lote, costo de la venta) de vender esa cantidad a ese precio, ya con las dos comisiones."""
    comprado, comision = round(lote["costo"] * cantidad / lote["cantidad"]), costo(precio * cantidad, _pct_venta(lote, config, dia))
    return precio * cantidad - comprado - comision, comprado, comision


def neto_compra(precio, cantidad, salida, config, dia):
    """(neto, costo de la compra, costo de la venta) de comprar a ese precio y vender ese mismo día a `salida`."""
    entrada = costo(precio * cantidad, config.get("nivel3.comision_compra_pct") or 0)
    neto, _, venta = neto_venta({"costo": precio * cantidad + entrada, "cantidad": cantidad, "abierto": dia}, cantidad, salida, config, dia)
    return neto, entrada, venta


def maximo_para_ganar(cantidad, salida, config, dia):
    """El mayor precio de compra que deja ganancia si se vende ese mismo día a `salida` (decisión 309)."""
    precio = int(salida)
    venta = _pct_venta({"abierto": dia}, config, dia)
    precio = min(precio, int(salida * (1 - venta / 100) / (1 + (config.get("nivel3.comision_compra_pct") or 0) / 100)) + 1)
    while precio > 0 and neto_compra(precio, cantidad, salida, config, dia)[0] <= 0:
        precio -= 1
    return precio


def con_lo_de_mas(lote, cantidad):
    """Esa parte del lote junto con lo que el titular compró de más en la misma compra de IOL (`de_mas`): al vender sale todo junto, así
    que la ganancia mínima se mide sobre el total (decisión 254). Sin nada de más, es esa parte del lote."""
    extra = lote.get("de_mas") or {"cantidad": 0, "costo": 0}
    otras = round(extra["cantidad"] * cantidad / lote["cantidad"])
    pagado = round(lote["costo"] * cantidad / lote["cantidad"]) + (round(extra["costo"] * otras / extra["cantidad"]) if otras else 0)
    return {"cantidad": cantidad + otras, "costo": pagado, "abierto": lote.get("abierto")}


def precio_minimo(lote, config, dia, ganancia, cantidad=None):
    """El menor precio al que esa venta deja esa ganancia en total, ya descontadas las comisiones. Sin `cantidad`, el lote entero."""
    return desde_que_gana([con_lo_de_mas(lote, cantidad or lote["cantidad"])], config, dia, ganancia)


def desde_que_gana(lotes, config, dia, ganancia=0):
    """Decisión 250: el menor precio al que vender todos esos lotes juntos deja esa ganancia en total, con las comisiones de cada uno.
    Sin ganancia pedida, el precio en que deja de perder. None sin lotes."""
    if not lotes:
        return None
    precio = ceil((sum(x["costo"] for x in lotes) + ganancia) / sum(x["cantidad"] * (1 - _pct_venta(x, config, dia) / 100) for x in lotes))
    while sum(neto_venta(x, x["cantidad"], precio, config, dia)[0] for x in lotes) < ganancia:  # por el redondeo
        precio += 1
    return precio


def franjas(lotes, config, dia):
    """Decisión 252: desde qué precio se gana y desde cuál se llega a la ganancia mínima del usuario; sin mínimo, solo lo primero."""
    propias = [x.get("delta_unidad") for x in lotes]  # lo que pide por acción el autor de cada compra
    minimo = ganancia_minima(config, max(propias) if propias and all(propias) else None, sum(x["cantidad"] for x in lotes), all(comprado_hoy(x, dia) for x in lotes))
    return {"gainFrom": desde_que_gana(lotes, config, dia), "minGain": minimo,
            "targetFrom": desde_que_gana(lotes, config, dia, minimo) if minimo else None}


def comprado_hoy(lote, dia):
    return (lote.get("abierto") or "")[:10] == dia


def preferencia(config, de_hoy=True):
    """La ganancia mínima que puso el usuario: una para lo que se vende el mismo día y otra para lo comprado antes (decisión 284). Sin la
    segunda rige la primera. None si no puso ninguna."""
    config = config or {}
    otra = None if de_hoy else config.get("nivel3.ganancia_minima_otro_dia")
    return config.get("nivel3.ganancia_minima_operacion") if otra is None else otra


def ganancia_minima(config, delta_unidad=None, cantidad=1, de_hoy=True):
    """Centavos netos que tiene que dejar una venta completa, sea de una acción o de muchas (decisión 254): el mayor entre la preferencia
    del usuario, que es por venta, y lo que pide la estrategia, que es por acción (I-034). A una estrategia que trae la suya no se le exige
    la de lo que pasó de día (decisión 284 h)."""
    return max(preferencia(config, de_hoy or bool(delta_unidad)) or 0, (delta_unidad or 0) * cantidad)


def alcanzan(saldo, precio, config):
    """Cuántas acciones se pueden pagar con ese saldo, con la comisión de compra."""
    return int(saldo // (precio * (1 + (config.get("nivel3.comision_compra_pct") or 0) / 100)))


def _pct_venta(lote, config, dia):
    # decisión 102: vender en el día lo comprado ese mismo día tiene la comisión bonificada por IOL
    if comprado_hoy(lote, dia) and config.get("nivel3.comision_venta_intradia_pct") is not None:
        return config["nivel3.comision_venta_intradia_pct"]
    return config.get("nivel3.comision_venta_pct") or 0
