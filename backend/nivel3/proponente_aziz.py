"""Motor mecánico del nivel 3 con las reglas de Andrew Aziz (decisión 127).

proponente_python.py deriva acá cuando la estrategia declara `nivel_3.modulo_mecanico: "aziz"`. Compra solo si el nivel 2
informó una estrategia cumplida (D1), con 2 a 1 (R1), stop conocido (R2) y sin arriesgar más del 2 % de la cuenta (R3). Agrega una
sola vez y solo si viene ganando (G1). La meta se fija al comprar y no se mueve (decisión 133): vende la mitad ahí y el resto en
el nivel siguiente (D4). De rojo a verde (E8) vende todo en la meta; la de la media móvil (E5) no tiene meta, sigue hasta que
pierde la media (D6). El stop y el fin de
rueda (D2, D3) no pasan por acá: son ventas obligadas (salidas.py)."""

from ..nivel2.aziz import zona
from .proponente import _esperar, _revision, entrada_revision, pesos, principal
from .proponente_python import _lotes_abiertos, _parametros
from .salidas import fin_de_rueda

LOTES_MAXIMOS = 2  # la entrada y un solo agregado (A:7: 400 acciones y otras 400 si va a favor)
SIN_TIEMPO = 6  # barras: desde las 16:00 no se compra; a las 16:10 ya se vende todo


def _cantidad(entrada, precio, stop):
    """La máxima por compra, sin pasar del saldo (con la comisión) ni del riesgo por operación (R3)."""
    config, cantidad = entrada.get("config") or {}, (entrada.get("config") or {}).get("nivel3.cantidad_maxima_compra") or 1
    saldo = (entrada.get("cartera") or {}).get("saldo_disponible")
    if isinstance(saldo, int):
        cantidad = min(cantidad, int(saldo // (precio * (1 + (config.get("nivel3.comision_compra_pct") or 0) / 100))))
        riesgo = _parametros(entrada).get("riesgo_maximo_cuenta_pct")
        if riesgo:
            cuenta = saldo + sum(x["costo"] for x in _lotes_abiertos(entrada))
            cantidad = min(cantidad, int(cuenta * riesgo / 100 // (precio - stop)))
    return cantidad


def comprar(entrada, escenario):
    precio, p = entrada["ultimo"], _parametros(entrada)
    if any(o.get("lado") == "COMPRA" for o in (entrada.get("cartera") or {}).get("ordenes_pendientes") or []):
        return _esperar("Ya hay una compra pendiente de esta empresa.")
    jugada = escenario.get("jugada")
    if not jugada:
        return _esperar(escenario.get("espera") or "No se cumple ninguna estrategia de Aziz (D5).")
    if p.get("cerrar_en_el_dia") and fin_de_rueda(entrada["corte"], SIN_TIEMPO):
        return _esperar("Queda muy poca rueda: no alcanza el tiempo para comprar y vender en el día (P1).")
    lotes = _lotes_abiertos(entrada)
    if any(x["costo"] / x["cantidad"] > precio for x in lotes):
        return _esperar("Hay un lote de esta empresa en pérdida: no se promedia a la baja (G1).")
    if len(lotes) >= LOTES_MAXIMOS:
        return _esperar("Ya se agregó una vez a esta posición (G1).")
    meta, stop = jugada["meta"], jugada["stop"]
    if stop >= precio or meta <= precio:
        return _esperar("La meta o el stop no dejan lugar para operar (R2).")
    beneficio, riesgo = meta - precio, precio - stop
    ratio, minimo = beneficio / riesgo, p.get("ratio_beneficio_riesgo_minimo")
    texto = f"{ratio:.1f}".replace(".", ",")
    if isinstance(minimo, (int, float)) and ratio < minimo:
        return _esperar(f"Se cumple {jugada['nombre']}, pero ganaría {pesos(beneficio)} y arriesgaría {pesos(riesgo)} por acción "
                        f"(meta {pesos(meta)}, stop {pesos(stop)}): {texto} a 1, menos que {minimo:g} a 1 (R1).")
    cantidad = _cantidad(entrada, precio, stop)
    if cantidad < 1:
        return _esperar("No alcanza el saldo, o se arriesgaría más de lo permitido en una operación (R3).")
    return {"evaluable": True, "accion": "COMPRAR", "modalidad": "INMEDIATA", "precio": precio, "cantidad": cantidad, "lote": None,
            "stop": stop, "meta": meta, "jugada": jugada["id"], "motivo": f"Estrategia {jugada['nombre']}: compra a {pesos(precio)}, meta {pesos(meta)}, stop {pesos(stop)} "
                                    f"({texto} a 1).",
            "fundamentos": (escenario.get("fundamentos") or [])[:3]}


def _metas(escenario, lote, ancho):
    """La meta fijada al comprar y los niveles que la siguen; sin meta guardada, los niveles por encima del precio. Siempre por
    encima de lo que costó cada acción: la meta nunca es vender perdiendo."""
    unitario, meta = lote["costo"] / lote["cantidad"], lote.get("meta")
    if meta is not None and meta > unitario:
        return [meta] + [v for v in escenario.get("niveles_siguientes") or [] if v > meta * (1 + ancho)]
    return [v for v in escenario.get("niveles_siguientes") or [escenario["objetivo_precio"]] if v > unitario]


def _venta(precio, cantidad, lote, motivo, escenario):
    return {"evaluable": True, "accion": "VENDER", "modalidad": "PROGRAMADA", "precio": precio, "cantidad": cantidad,
            "lote": lote["id"], "motivo": motivo, "fundamentos": (escenario.get("fundamentos") or [])[:3]}


def _otra_venta(entrada, lote, menos=None):
    """Límite de la otra venta pendiente de este lote (la de la primera mitad o la del resto), o None."""
    return next((o["limite"] for o in (entrada.get("cartera") or {}).get("ordenes_pendientes") or []
                 if o.get("lado") == "VENTA" and o.get("limite") and o.get("id") != menos
                 and (o.get("lote") or {}).get("id") == lote["id"]), None)


def vender(entrada, escenario):
    lotes = entrada.get("lotes") or []
    if not lotes:
        return _esperar("No hay lote para vender.")
    lotes = [x for x in lotes if x.get("jugada") != "E5"]
    if not lotes:
        return _esperar("Se deja correr la suba: se vende cuando pierda la media que la sostiene (D6).")
    lote = min(lotes, key=lambda x: x["costo"] / x["cantidad"])
    metas, primera = _metas(escenario, lote, zona(entrada.get("config"))), _otra_venta(entrada, lote)
    if primera is not None:  # la mitad ya espera en el primer nivel: el resto va al siguiente
        metas = [v for v in metas if v > primera]
    if not metas:
        return _esperar("No hay un nivel por encima que marque dónde vender: se espera, con el stop puesto.")
    entero = lote.get("comprada") or lote["cantidad"]
    if primera is None and lote["cantidad"] < entero and metas[0] == lote.get("meta") and len(metas) > 1:
        metas = metas[1:]  # la primera mitad ya se vendió en la meta
    cantidad, motivo = lote["cantidad"], f"Vende en el próximo nivel, {pesos(metas[0])}."
    if (_parametros(entrada).get("vender_mitad_en_el_primer_nivel") and primera is None and cantidad == entero and cantidad > 1
            and lote.get("jugada") != "E8"):
        cantidad = (cantidad + 1) // 2
        motivo = f"Vende la mitad ({cantidad}) en el primer nivel, {pesos(metas[0])}."
    if metas[0] <= entrada["ultimo"]:  # ya llegó: se vende al precio actual, que es igual o mejor
        return {**_venta(entrada["ultimo"], cantidad, lote, "Llegó a la meta. " + motivo, escenario), "modalidad": "INMEDIATA"}
    return _venta(metas[0], cantidad, lote, motivo, escenario)


def revisar(entrada):
    """La venta con la meta fijada al comprar no se toca (decisión 133). Sin esa meta, sigue a su nivel: se cambia si se movió más
    que la zona."""
    orden, escenario = entrada["revision"], principal(entrada["proyeccion"])
    if orden["lado"] == "COMPRA":
        nueva = proponer(entrada_revision(entrada))
        if nueva.get("evaluable") and nueva["accion"] == "ESPERAR":
            return {**_revision("CANCELAR"), "motivo": "Ya no conviene: " + nueva["motivo"]}
        return nueva if not nueva.get("evaluable") else {**_revision("MANTENER"), "motivo": "Se mantiene la compra: la estrategia se sigue cumpliendo."}
    lote, limite = orden.get("lote"), orden.get("limite")
    if not lote or not limite:
        return {**_revision("MANTENER"), "motivo": "Se mantiene la venta: ya está en camino."}
    if lote.get("meta") is not None:
        return {**_revision("MANTENER"), "motivo": "Se mantiene la venta: la meta se fijó al comprar."}
    metas, otra = _metas(escenario, lote, zona(entrada.get("config"))), _otra_venta(entrada, lote, orden["id"])
    if otra is not None and otra < limite:
        metas = [v for v in metas if v > otra]
    if not metas or abs(metas[0] - limite) <= limite * zona(entrada.get("config")):
        return {**_revision("MANTENER"), "motivo": "Se mantiene la venta: su nivel prácticamente no cambió."}
    return {**_venta(metas[0], orden["cantidad"], lote, f"El nivel se movió: la venta pasa de {pesos(limite)} a {pesos(metas[0])}.",
                     escenario), "accion": "MODIFICAR"}


def proponer(entrada):
    escenario = principal(entrada["proyeccion"])
    if escenario is None or escenario.get("objetivo_precio") is None or entrada.get("ultimo") is None:
        return {"evaluable": False,
                "motivo": "El nivel 2 no entregó un objetivo de precio; no hay con qué evaluar la entrada o la salida."}
    if entrada.get("revision"):
        return revisar(entrada)
    return comprar(entrada, escenario) if entrada["intencion"] == "COMPRA" else vender(entrada, escenario)
