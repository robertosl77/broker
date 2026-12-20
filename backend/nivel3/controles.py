"""Controles determinísticos de Python (veto). Importes en centavos; no se delega dinero a la IA.

Ajustan el exceso de cantidad y revalidan; rechazan si el delta o los controles siguen fallando. No hay
valores por defecto para lo que las bases dejan sin definir: sin ese parámetro no se opera."""

REQUERIDOS = ("nivel3.delta_minimo_neto", "nivel3.comision_compra_pct", "nivel3.comision_venta_pct")


def _costo(monto, pct):
    return round(monto * pct / 100)


def controlar(propuesta, contexto, config):
    """Devuelve {validacion: APROBADA|AJUSTADA|VETADA, cantidad_validada, vetos[], calculos{}}."""
    accion = propuesta["accion"]
    if accion == "ESPERAR":
        return {"validacion": "APROBADA", "cantidad_validada": 0, "vetos": [], "calculos": {}}
    faltan = [k for k in REQUERIDOS if config.get(k) is None]
    if faltan:
        return _veto("PARAMETRO_NO_DEFINIDO", "Falta definir en la aplicación: " + ", ".join(faltan) + ".")
    delta, c_compra, c_venta = (config[k] for k in REQUERIDOS)
    precio, objetivo = propuesta["precio"], contexto["objetivo"]
    propuesta_cant = propuesta["cantidad"]
    if propuesta_cant <= 0:
        return _veto("CANTIDAD_INVALIDA", "La cantidad propuesta debe ser mayor que cero.")
    if accion == "COMPRAR":
        cantidad = min(propuesta_cant, config["nivel3.cantidad_maxima_compra"])
        if cantidad <= 0:
            return _veto("CANTIDAD_INVALIDA", "La cantidad máxima configurada es cero.")
        monto = precio * cantidad
        costo_entrada = _costo(monto, c_compra)
        costo_salida = _costo(objetivo * cantidad, c_venta)
        neto = (objetivo - precio) * cantidad - costo_entrada - costo_salida
        calculos = {"monto": monto, "costo_compra": costo_entrada, "costo_venta_previsto": costo_salida,
                    "neto_esperado": neto, "delta_minimo": delta, "saldo_disponible": contexto["saldo"]}
        if contexto["saldo"] < monto + costo_entrada:
            return _veto("SALDO_INSUFICIENTE", "El saldo disponible no alcanza para la compra y sus costos.", cantidad, calculos)
        if neto < delta:
            return _veto("DELTA_INSUFICIENTE", "La ganancia neta esperada no alcanza el mínimo configurado.", cantidad, calculos)
    else:
        lote = next((x for x in contexto["lotes"] if x["id"] == propuesta["lote"]), None)
        if lote is None:
            return _veto("LOTE_INEXISTENTE", "El lote propuesto no existe o no tiene saldo.")
        cantidad = min(propuesta_cant, lote["cantidad"])
        costo_lote = round(lote["costo"] * cantidad / lote["cantidad"])
        bruto = precio * cantidad
        costo_salida = _costo(bruto, c_venta)
        neto = bruto - costo_lote - costo_salida
        calculos = {"bruto": bruto, "costo_lote": costo_lote, "costo_venta": costo_salida,
                    "neto_esperado": neto, "delta_minimo": delta}
        if neto < delta:
            return _veto("DELTA_INSUFICIENTE", "La venta no alcanza la ganancia neta mínima configurada.", cantidad, calculos)
    return {"validacion": "AJUSTADA" if cantidad != propuesta_cant else "APROBADA",
            "cantidad_validada": cantidad, "vetos": [], "calculos": calculos}


def _veto(codigo, motivo, cantidad=0, calculos=None):
    return {"validacion": "VETADA", "cantidad_validada": cantidad,
            "vetos": [{"codigo": codigo, "motivo": motivo}], "calculos": calculos or {}}
