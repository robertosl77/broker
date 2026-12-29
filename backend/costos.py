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


def precio_minimo(lote, config, dia, ganancia):
    """El menor precio de venta que deja esa ganancia por acción, ya descontadas las comisiones."""
    pct, cantidad = _pct_venta(lote, config, dia), lote["cantidad"]
    precio = ceil((lote["costo"] / cantidad + ganancia) / (1 - pct / 100))
    while precio * cantidad - costo(precio * cantidad, pct) - lote["costo"] < ganancia * cantidad:  # por el redondeo
        precio += 1
    return precio


def desde_que_gana(lotes, config, dia, ganancia=0):
    """Decisión 250: el menor precio al que vender todos esos lotes juntos deja esa ganancia por acción, con las comisiones de cada uno.
    Sin ganancia pedida, el precio en que deja de perder. None sin lotes."""
    if not lotes:
        return None
    precio = ceil(sum(x["costo"] + ganancia * x["cantidad"] for x in lotes) / sum(x["cantidad"] * (1 - _pct_venta(x, config, dia) / 100) for x in lotes))
    while sum(neto_venta(x, x["cantidad"], precio, config, dia)[0] for x in lotes) < ganancia * sum(x["cantidad"] for x in lotes):  # por el redondeo
        precio += 1
    return precio


def franjas(lotes, config, dia):
    """Decisión 252: desde qué precio se gana y desde cuál se llega a la ganancia mínima del usuario; sin mínimo, solo lo primero."""
    minimo = ganancia_minima(config)
    return {"gainFrom": desde_que_gana(lotes, config, dia), "minGain": minimo,
            "targetFrom": desde_que_gana(lotes, config, dia, minimo) if minimo else None}


def ganancia_minima(config, delta_unidad=None):
    """Centavos netos que tiene que dejar cada acción: el mayor entre la preferencia del usuario y lo que pide la estrategia (I-034)."""
    return max((config or {}).get("nivel3.ganancia_minima_operacion") or 0, delta_unidad or 0)


def alcanzan(saldo, precio, config):
    """Cuántas acciones se pueden pagar con ese saldo, con la comisión de compra."""
    return int(saldo // (precio * (1 + (config.get("nivel3.comision_compra_pct") or 0) / 100)))


def _pct_venta(lote, config, dia):
    # decisión 102: vender en el día lo comprado ese mismo día tiene la comisión bonificada por IOL
    if (lote.get("abierto") or "")[:10] == dia and config.get("nivel3.comision_venta_intradia_pct") is not None:
        return config["nivel3.comision_venta_intradia_pct"]
    return config.get("nivel3.comision_venta_pct") or 0
