"""Los controles de una operación antes de enviarla. Los hace Python: no se delega dinero a la IA. Importes en centavos.

Una compra se achica a la cantidad máxima y a la parte de la empresa (decisión 207), y no sale sin saldo. Una venta pasa por los
límites de `limites.py`. Sin los costos configurados no se opera."""

from .. import costos
from ..costos import pesos
from . import limites

REQUERIDOS = ("nivel3.comision_compra_pct", "nivel3.comision_venta_pct")


def entran_en(tope, precio, comision):
    """Cuántas acciones entran en lo que le queda a la empresa. Si todavía no tiene nada puesto, al menos una, aunque cueste más."""
    maximo, puesto = tope
    cantidad = max(0, int((maximo - puesto) // (precio * (1 + comision / 100))))
    return cantidad or int(not puesto)


def alcance(saldo, tope, precio, config):
    """Para cuántas acciones alcanza el saldo y cuántas entran en la parte de la empresa, contadas hasta la cantidad máxima por compra:
    así se entiende la decisión sin que se pueda deducir el saldo (decisión 248). None si falta un dato."""
    comision, maximo = config.get("nivel3.comision_compra_pct"), config.get("nivel3.cantidad_maxima_compra")
    if not precio or saldo is None or comision is None or not maximo:
        return None
    return {"precio": precio, "maximo": maximo, "alcanza": max(0, min(maximo, costos.alcanzan(saldo, precio, config))),
            "empresa": min(maximo, entran_en(tope, precio, comision)) if tope else None}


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
    if propuesta["cantidad"] <= 0:
        return _veto("CANTIDAD_INVALIDA", "La cantidad propuesta debe ser mayor que cero.")
    return (_compra if accion == "COMPRAR" else _venta)(propuesta, contexto, config)


def _compra(propuesta, contexto, config):
    precio, stop, objetivo = propuesta["precio"], propuesta.get("stop"), contexto.get("objetivo")
    c_compra = config["nivel3.comision_compra_pct"]
    if any(o["lado"] == "COMPRA" for o in contexto.get("ordenes_pendientes", [])):
        return _veto("ORDEN_PENDIENTE", "Ya hay una compra pendiente de este instrumento: se mantiene y no se emite otra.")
    if contexto.get("exige_stop") and (stop is None or stop >= precio):
        return _veto("SIN_STOP", "No hay un stop definido debajo de la compra: esta estrategia no opera sin él.")
    cantidad = min(propuesta["cantidad"], config["nivel3.cantidad_maxima_compra"])
    if cantidad <= 0:
        return _veto("CANTIDAD_INVALIDA", "La cantidad máxima configurada es cero.")
    nota = None
    if contexto.get("tope"):  # decisión 207
        maximo, puesto = contexto["tope"]
        entran = entran_en(contexto["tope"], precio, c_compra)
        if not entran:
            return _veto("TOPE_EMPRESA", f"Esta empresa ya tiene {pesos(puesto)} de los {pesos(maximo)} que le tocan: no entra otra acción.")
        if entran < cantidad:
            nota, cantidad = f"Se compran {entran} y no {cantidad}: el máximo para cada empresa es {pesos(maximo)}.", entran
    monto = precio * cantidad
    costo_entrada = costos.costo(monto, c_compra)
    # decisión 309: la salida prevista es de acá al cierre, así que se cuenta la comisión de vender en el día. Sin salida prevista no hay
    # con qué medir. La ganancia mínima se sigue exigiendo solo al vender (decisión 101)
    neto, _, costo_salida = (None, None, None) if objetivo is None else costos.neto_compra(precio, cantidad, objetivo, config, contexto.get("dia"))
    exige = objetivo is not None and not contexto.get("delta_por_unidad")  # la que trae su propia ganancia mínima no vende perdiendo: espera
    calculos = {"monto": monto, "costo_compra": costo_entrada, "costo_venta_previsto": costo_salida,
                "neto_esperado": neto, "delta_minimo": None, "saldo_disponible": contexto["saldo"],
                "precio_maximo": costos.maximo_para_ganar(cantidad, objetivo, config, contexto.get("dia")) if exige else None}
    if exige and (motivo := limites.no_cubre(precio, objetivo, neto)):
        return _veto(limites.NO_CUBRE, motivo, cantidad, calculos)
    if contexto["saldo"] < monto + costo_entrada:
        return _veto("SALDO_INSUFICIENTE", "El saldo disponible no alcanza para la compra y sus costos.", cantidad, calculos)
    if contexto.get("tope"):
        calculos.update(tope_empresa=contexto["tope"][0], puesto_en_la_empresa=contexto["tope"][1], ajuste=nota)
    return _aprobada(propuesta, cantidad, calculos)


def _venta(propuesta, contexto, config):
    lote = next((x for x in contexto["lotes"] if x["id"] == propuesta["lote"]), None)
    if lote is None:
        return _veto("LOTE_INEXISTENTE", "El lote propuesto no existe o no tiene saldo.")
    precio, cantidad = propuesta["precio"], min(propuesta["cantidad"], lote["cantidad"])
    delta_unidad, obligada = contexto.get("delta_por_unidad"), bool(propuesta.get("salida_obligada"))
    neto, costo_lote, costo_salida = costos.neto_venta(lote, cantidad, precio, config, contexto.get("dia"))
    completo = neto_completo(lote, cantidad, precio, config, contexto.get("dia"))
    de_hoy, junta = costos.comprado_hoy(lote, contexto.get("dia")) or bool(delta_unidad), contexto.get("junta")
    minimo, limite = limites.minimo_exigido(config, cantidad, delta_unidad, obligada, de_hoy), limites.limite_perdida(config)
    calculos = {"bruto": precio * cantidad, "costo_lote": costo_lote, "costo_venta": costo_salida, "neto_esperado": neto,
                "delta_minimo": minimo,
                "perdida_maxima_lote_pct": limite, "perdida_maxima": None if limite is None else round(costo_lote * limite / 100)}
    if junta and neto >= 0:  # decisión 284: juntas ya llegaron al mínimo; el menor precio admitido es el mismo para todas
        return _aprobada(propuesta, cantidad, {**calculos, "delta_minimo": junta["minimo"], "precio_minimo": junta["piso"], "junta": junta,
                                               "ajuste": f"Se venden {len(junta['lotes'])} compras juntas: entre todas dejan {pesos(junta['neto'])} y tu ganancia mínima es {pesos(junta['minimo'])}."})
    freno = limites.freno(neto, costo_lote, cantidad, config, delta_unidad, obligada, completo, de_hoy)
    if freno == limites.PIERDE:
        return _veto(freno, f"La venta perdería {pesos(-neto)} con las comisiones, más que el {limites.pct(limite)} de lo que costó el lote. El lote espera." if limite else
                     "La venta dejaría pérdida después de las comisiones y tu pérdida máxima es 0 %. El lote espera.", cantidad, calculos)
    if freno:
        return _veto(freno, f"La venta completa no llega a tu ganancia mínima de {pesos(minimo)}{'' if de_hoy else ' para lo comprado otro día'}, ya descontadas las comisiones.", cantidad, calculos)
    if minimo is not None:  # si el precio baja antes de ejecutarse, tampoco se vende por menos
        calculos["precio_minimo"] = costos.precio_minimo(lote, config, contexto.get("dia"), minimo, cantidad)
        if neto < minimo:
            calculos["ajuste"] = "Con todo lo que compraste en IOL llega a tu ganancia mínima."
    return _aprobada(propuesta, cantidad, calculos)


def neto_completo(lote, cantidad, precio, config, dia):
    """Lo que deja la venta contando también lo que el titular compró de más en IOL (decisión 254)."""
    todo = costos.con_lo_de_mas(lote, cantidad)
    return costos.neto_venta(todo, todo["cantidad"], precio, config, dia)[0]


def _aprobada(propuesta, cantidad, calculos):
    return {"validacion": "AJUSTADA" if cantidad != propuesta["cantidad"] else "APROBADA",
            "cantidad_validada": cantidad, "vetos": [], "calculos": calculos}


def _veto(codigo, motivo, cantidad=0, calculos=None):
    return {"validacion": "VETADA", "cantidad_validada": cantidad,
            "vetos": [{"codigo": codigo, "motivo": motivo}], "calculos": calculos or {}}
