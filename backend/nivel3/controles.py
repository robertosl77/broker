"""Controles determinísticos de Python (veto). Importes en centavos; no se delega dinero a la IA.

Ajustan el exceso de cantidad y revalidan; rechazan si el delta o los controles siguen fallando. El delta
mínimo NO es universal (I-034): solo rige si la estrategia vigente lo declara (`delta_por_unidad`, en centavos
por unidad). Sin los costos configurados no se puede calcular la ganancia neta y no se opera."""

REQUERIDOS = ("nivel3.comision_compra_pct", "nivel3.comision_venta_pct")


def _costo(monto, pct):
    return round(monto * pct / 100)


def controlar(propuesta, contexto, config):
    """Devuelve {validacion: APROBADA|AJUSTADA|VETADA, cantidad_validada, vetos[], calculos{}}."""
    accion = propuesta["accion"]
    if accion == "ESPERAR":
        return {"validacion": "APROBADA", "cantidad_validada": 0, "vetos": [], "calculos": {}}
    if not contexto.get("mercado_abierto", True):
        return _veto("FUERA_DE_HORARIO", "El mercado está cerrado: no se emiten órdenes.")
    faltan = [k for k in REQUERIDOS if config.get(k) is None]
    if faltan:
        return _veto("PARAMETRO_NO_DEFINIDO", "Falta definir en la aplicación: " + ", ".join(faltan) + ".")
    c_compra, c_venta = (config[k] for k in REQUERIDOS)
    delta_unidad = contexto.get("delta_por_unidad")
    precio, objetivo = propuesta["precio"], contexto.get("objetivo")
    propuesta_cant = propuesta["cantidad"]
    if propuesta_cant <= 0:
        return _veto("CANTIDAD_INVALIDA", "La cantidad propuesta debe ser mayor que cero.")
    if accion == "COMPRAR":
        if any(o["lado"] == "COMPRA" for o in contexto.get("ordenes_pendientes", [])):
            return _veto("ORDEN_PENDIENTE", "Ya hay una compra pendiente de este instrumento: se mantiene y no se emite otra.")
        cantidad = min(propuesta_cant, config["nivel3.cantidad_maxima_compra"])
        if cantidad <= 0:
            return _veto("CANTIDAD_INVALIDA", "La cantidad máxima configurada es cero.")
        monto = precio * cantidad
        costo_entrada = _costo(monto, c_compra)
        # objetivo = salida prevista por el nivel 2 (decisión 85); sin ella no se puede estimar la ganancia
        costo_salida = None if objetivo is None else _costo(objetivo * cantidad, c_venta)
        neto = None if objetivo is None else (objetivo - precio) * cantidad - costo_entrada - costo_salida
        calculos = {"monto": monto, "costo_compra": costo_entrada, "costo_venta_previsto": costo_salida,
                    "neto_esperado": neto, "delta_minimo": None if delta_unidad is None else delta_unidad * cantidad,
                    "saldo_disponible": contexto["saldo"]}
        if contexto["saldo"] < monto + costo_entrada:
            return _veto("SALDO_INSUFICIENTE", "El saldo disponible no alcanza para la compra y sus costos.", cantidad, calculos)
        # decisión 87: control común de compra; con el delta de la estrategia (I-034) rige el mayor
        minimo_compra = config.get("nivel3.ganancia_minima_compra")
        delta_compra = delta_unidad if minimo_compra is None else max(delta_unidad or 0, minimo_compra)
        calculos["delta_minimo"] = None if delta_compra is None else delta_compra * cantidad
        if delta_compra is not None and neto is None:
            return _veto("SIN_SALIDA_PREVISTA", "El nivel 2 no prevé un precio de salida: no se puede medir la ganancia mínima.", cantidad, calculos)
        if minimo_compra is not None and neto <= 0:
            return _veto("GANANCIA_NO_POSITIVA", "La suba prevista no cubre los costos de compra y venta: la compra daría pérdida.", cantidad, calculos)
        if delta_compra is not None and neto < delta_compra * cantidad:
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
                    "neto_esperado": neto, "delta_minimo": None if delta_unidad is None else delta_unidad * cantidad}
        if delta_unidad is not None and neto < delta_unidad * cantidad:
            return _veto("DELTA_INSUFICIENTE", "La venta no alcanza la ganancia neta mínima de la estrategia.", cantidad, calculos)
    return {"validacion": "AJUSTADA" if cantidad != propuesta_cant else "APROBADA",
            "cantidad_validada": cantidad, "vetos": [], "calculos": calculos}


def _veto(codigo, motivo, cantidad=0, calculos=None):
    return {"validacion": "VETADA", "cantidad_validada": cantidad,
            "vetos": [{"codigo": codigo, "motivo": motivo}], "calculos": calculos or {}}
