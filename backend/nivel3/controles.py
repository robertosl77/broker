"""Controles determinísticos de Python (veto). Importes en centavos; no se delega dinero a la IA.

Ajustan el exceso de cantidad y revalidan; rechazan si el delta o los controles siguen fallando. La ganancia
mínima de la operación se controla al VENDER (decisión 101): la preferencia del usuario o el delta de la
estrategia (`delta_por_unidad`, centavos por unidad), el mayor. Las ventas negativas se controlan contra el saldo
neto diario confirmado por empresa y con límite 0 no se permiten; las salidas obligadas
esperan la ganancia mínima solo con ese límite en 0 (decisión 229). Una compra no deja en la empresa más plata que su parte (decisión 207). Sin los costos configurados no se opera."""

from math import ceil

REQUERIDOS = ("nivel3.comision_compra_pct", "nivel3.comision_venta_pct")


def _costo(monto, pct):
    return round(monto * pct / 100)


CLAVE_PERDIDA = "nivel3.delta_perdida_diaria_empresa"


def limite_perdida(config):
    """Centavos netos por instrumento/jornada. None = régimen anterior sin límite."""
    config = config or {}
    if CLAVE_PERDIDA in config:
        return config[CLAVE_PERDIDA]
    return 0 if config.get("nivel3.permitir_perdida") is False else None


def perdida_autorizada(balance, neto, config):
    """Solo las ventas negativas consumen presupuesto; nunca cuenta una ganancia futura. Con límite 0 ninguna venta puede perder,
    tampoco si lo ganado hoy en la empresa la cubre (decisión 229)."""
    limite = limite_perdida(config)
    return neto >= 0 or limite is None or (limite > 0 and balance is not None and balance + neto >= -limite)


def minimo_por_accion(config, delta_unidad=None):
    """Centavos netos que tiene que dejar cada acción: el mayor entre la preferencia del usuario y el delta de la estrategia."""
    return max((config or {}).get("nivel3.ganancia_minima_operacion") or 0, delta_unidad or 0)


def neto_venta(lote, cantidad, precio, config, dia):
    """(neto, costo del lote, costo de la venta) de vender esa cantidad a ese precio, ya con las dos comisiones."""
    pct = config.get("nivel3.comision_venta_pct") or 0
    # decisión 102: vender en el día lo comprado ese mismo día tiene la comisión bonificada por IOL
    if (lote.get("abierto") or "")[:10] == dia and config.get("nivel3.comision_venta_intradia_pct") is not None:
        pct = config["nivel3.comision_venta_intradia_pct"]
    costo, comision = round(lote["costo"] * cantidad / lote["cantidad"]), _costo(precio * cantidad, pct)
    return precio * cantidad - costo - comision, costo, comision


def permite_perdida(config):
    """«Permitir vender en pérdida» (decisión 199). Sin el dato, sí: cada estrategia sigue su libro."""
    return CLAVE_PERDIDA in (config or {}) or (config or {}).get("nivel3.permitir_perdida") is not False


def precio_minimo(lote, config, dia, delta_unidad=None):
    """El menor precio de venta que deja la ganancia mínima por acción, ya descontadas las comisiones."""
    pct = config.get("nivel3.comision_venta_pct") or 0
    if (lote.get("abierto") or "")[:10] == dia and config.get("nivel3.comision_venta_intradia_pct") is not None:
        pct = config["nivel3.comision_venta_intradia_pct"]
    ganancia, cantidad = minimo_por_accion(config, delta_unidad), lote["cantidad"]
    precio = ceil((lote["costo"] / cantidad + ganancia) / (1 - pct / 100))
    while precio * cantidad - _costo(precio * cantidad, pct) - lote["costo"] < ganancia * cantidad:  # por el redondeo
        precio += 1
    return precio


def _entran(tope, precio, comision):
    """Cuántas acciones entran en lo que le queda a la empresa. Si todavía no tiene nada puesto, al menos una, aunque cueste más."""
    maximo, puesto = tope
    cantidad = max(0, int((maximo - puesto) // (precio * (1 + comision / 100))))
    return cantidad or int(not puesto)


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
        stop = propuesta.get("stop")
        if contexto.get("exige_stop") and (stop is None or stop >= precio):
            return _veto("SIN_STOP", "No hay un stop definido debajo de la compra: esta estrategia no opera sin él.")
        cantidad = min(propuesta_cant, config["nivel3.cantidad_maxima_compra"])
        if cantidad <= 0:
            return _veto("CANTIDAD_INVALIDA", "La cantidad máxima configurada es cero.")
        nota = None
        if contexto.get("tope"):  # decisión 207
            from .proponente import pesos
            maximo, puesto = contexto["tope"]
            entran = _entran(contexto["tope"], precio, c_compra)
            if not entran:
                return _veto("TOPE_EMPRESA", f"Esta empresa ya tiene {pesos(puesto)} de los {pesos(maximo)} que le tocan: no entra otra acción.")
            if entran < cantidad:
                nota, cantidad = f"Se compran {entran} y no {cantidad}: el máximo para cada empresa es {pesos(maximo)}.", entran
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
        # decisión 101 (reemplaza el control de compra de la decisión 87): la compra busca el precio más bajo y
        # no se frena por la ganancia; la ganancia mínima de la operación se exige al vender. El neto esperado
        # queda solo como dato informativo.
        calculos["delta_minimo"] = None
        if contexto.get("tope"):
            calculos.update(tope_empresa=contexto["tope"][0], puesto_en_la_empresa=contexto["tope"][1], ajuste=nota)
    else:
        lote = next((x for x in contexto["lotes"] if x["id"] == propuesta["lote"]), None)
        if lote is None:
            return _veto("LOTE_INEXISTENTE", "El lote propuesto no existe o no tiene saldo.")
        cantidad = min(propuesta_cant, lote["cantidad"])
        bruto = precio * cantidad
        neto, costo_lote, costo_salida = neto_venta(lote, cantidad, precio, config, contexto.get("dia"))
        # decisión 101: ganancia mínima de la operación compra-venta, por acción y ya descontadas las comisiones.
        # Rige el mayor entre la preferencia del usuario y el delta de la estrategia (I-034). Sin ninguno de los
        # dos no hay mínimo (la estrategia puede vender en pérdida).
        minimo = config.get("nivel3.ganancia_minima_operacion")
        delta = delta_unidad if minimo is None else max(delta_unidad or 0, minimo)
        permite = permite_perdida(config)
        if not permite:
            delta = delta or 0
        calculos = {"bruto": bruto, "costo_lote": costo_lote, "costo_venta": costo_salida,
                    "neto_esperado": neto, "delta_minimo": None if delta is None else delta * cantidad}
        if not permite:  # si el precio baja antes de ejecutarse, tampoco se vende por menos
            calculos["precio_minimo"] = precio_minimo(lote, config, contexto.get("dia"), delta_unidad)
        # decisión 127: cortar la pérdida en el stop o cerrar en el día no espera una ganancia mínima, si el usuario lo permite
        if CLAVE_PERDIDA in config:
            balance, limite = contexto.get("balance_empresa_dia"), limite_perdida(config)
            calculos.update(balance_empresa_dia=balance, delta_perdida_diaria_empresa=limite,
                            balance_si_vende=None if balance is None else balance + neto)
            if not perdida_autorizada(balance, neto, config):
                motivo = ("La venta excedería el delta de pérdida diaria de esta empresa, o no hay balance confirmado. El lote espera." if limite else
                          "La venta dejaría pérdida después de las comisiones y tu límite de pérdida es $ 0. El lote espera.")
                return _veto("DELTA_PERDIDA_DIARIA", motivo, cantidad, calculos)
            # decisión 229: con límite 0 toda venta espera la ganancia mínima, también el stop, el cambio de tendencia y el fin de la
            # rueda. Con un límite mayor, esas tres salidas pueden dejar menos; una venta común, nunca
            if limite is not None:
                delta = delta or 0
            if delta is not None and (limite == 0 or not propuesta.get("salida_obligada")):
                if neto < delta * cantidad:
                    return _veto("DELTA_INSUFICIENTE", "La venta no deja la ganancia mínima por acción, ya descontadas las comisiones.", cantidad, calculos)
                calculos["precio_minimo"] = precio_minimo(lote, config, contexto.get("dia"), delta_unidad)
        elif delta is not None and neto < delta * cantidad and not (permite and propuesta.get("salida_obligada")):
            return _veto("DELTA_INSUFICIENTE", "La venta no deja la ganancia mínima por acción, ya descontadas las comisiones.", cantidad, calculos)
    return {"validacion": "AJUSTADA" if cantidad != propuesta_cant else "APROBADA",
            "cantidad_validada": cantidad, "vetos": [], "calculos": calculos}


def _veto(codigo, motivo, cantidad=0, calculos=None):
    return {"validacion": "VETADA", "cantidad_validada": cantidad,
            "vetos": [{"codigo": codigo, "motivo": motivo}], "calculos": calculos or {}}
