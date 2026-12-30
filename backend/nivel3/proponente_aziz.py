"""Motor mecánico del nivel 3 con las reglas de Andrew Aziz (decisión 127).

proponente_python.py deriva acá cuando la estrategia declara `nivel_3.modulo_mecanico: "aziz"`. Compra solo si el nivel 2
informó una estrategia cumplida (D1), con 2 a 1 (R1), stop conocido (R2) y sin arriesgar más del 2 % de la cuenta (R3). Agrega una
sola vez y solo si viene ganando (G1). La meta se fija al comprar y no se mueve (decisión 133): vende la mitad ahí y el resto en
el nivel siguiente (D4). De rojo a verde (E8) vende todo en la meta; la de la media móvil (E5) no tiene meta, sigue hasta que
pierde la media (D6). El stop y el fin de
rueda (D2, D3) no pasan por acá: son ventas obligadas (salidas.py)."""

from .. import costos, tecnica
from ..nivel2.aziz import JUGADAS, NIVEL_1, PROXIMO_NIVEL, zona
from .proponente import _esperar, _revision, entrada_revision, pesos, principal
from .proponente_python import _lotes_abiertos, _parametros
from .salidas import fin_de_rueda

LOTES_MAXIMOS = 2  # la entrada y un solo agregado (A:7: 400 acciones y otras 400 si va a favor)
SIN_TIEMPO = 6  # barras: desde las 17:30 no se compra; a las 17:40 ya se vende todo


def _meta_de(lote):
    nombre = JUGADAS.get(lote.get("jugada"))
    return tecnica.es(f"Meta de la jugada {nombre}", *NIVEL_1[lote["jugada"]]) if nombre and lote.get("meta") is not None else PROXIMO_NIVEL


def _cantidad(entrada, precio, stop):
    """La máxima por compra, sin pasar del saldo (con la comisión) ni del riesgo por operación (R3)."""
    config, cantidad = entrada.get("config") or {}, (entrada.get("config") or {}).get("nivel3.cantidad_maxima_compra") or 1
    saldo = (entrada.get("cartera") or {}).get("saldo_disponible")
    if isinstance(saldo, int):
        cantidad = min(cantidad, costos.alcanzan(saldo, precio, config))
        riesgo = _parametros(entrada).get("riesgo_maximo_cuenta_pct")
        if riesgo:
            cuenta = saldo + sum(x["costo"] for x in _lotes_abiertos(entrada))
            cantidad = min(cantidad, int(cuenta * riesgo / 100 // (precio - stop)))
    return cantidad


def comprar(entrada, escenario):
    precio, p = entrada["ultimo"], _parametros(entrada)
    if any(o.get("lado") == "COMPRA" for o in (entrada.get("cartera") or {}).get("ordenes_pendientes") or []):
        return _esperar("Ya hay una compra pendiente de esta empresa.", tecnica.PENDIENTE)
    jugada = escenario.get("jugada")
    if not jugada:
        return _esperar(escenario.get("espera") or "No se cumple ninguna estrategia de Aziz (D5).", escenario.get("tecnica"))
    suya = tecnica.es(f"Jugada {jugada['nombre']}", "accion_en_juego 5min", *NIVEL_1[jugada["id"]])
    if p.get("cerrar_en_el_dia") and fin_de_rueda(entrada["corte"], SIN_TIEMPO):
        return _esperar("Queda muy poca rueda: no alcanza el tiempo para comprar y vender en el día (P1).", tecnica.HORARIO)
    lotes = _lotes_abiertos(entrada)
    if any(x["costo"] / x["cantidad"] > precio for x in lotes):
        return _esperar("Hay un lote de esta empresa en pérdida: no se promedia a la baja (G1).", tecnica.regla("No promediar a la baja (G1)"))
    if len(lotes) >= LOTES_MAXIMOS:
        return _esperar("Ya se agregó una vez a esta posición (G1).", tecnica.regla("Un solo agregado (G1)"))
    meta, stop = jugada["meta"], jugada["stop"]
    if stop >= precio or meta <= precio:
        return _esperar("La meta o el stop no dejan lugar para operar (R2).", tecnica.regla("Meta y stop válidos (R2)", *suya["nivel1"]))
    beneficio, riesgo = meta - precio, precio - stop
    ratio, minimo = beneficio / riesgo, p.get("ratio_beneficio_riesgo_minimo")
    texto = f"{ratio:.1f}".replace(".", ",")
    if isinstance(minimo, (int, float)) and ratio < minimo:
        return _esperar(f"Se cumple {jugada['nombre']}, pero ganaría {pesos(beneficio)} y arriesgaría {pesos(riesgo)} por acción "
                        f"(meta {pesos(meta)}, stop {pesos(stop)}): {texto} a 1, menos que {minimo:g} a 1 (R1).",
                        tecnica.regla(f"Ganar {minimo:g} por cada 1 en riesgo (R1)", *suya["nivel1"]))
    cantidad = _cantidad(entrada, precio, stop)
    if cantidad < 1:
        return _esperar("No alcanza el saldo, o se arriesgaría más de lo permitido en una operación (R3).", tecnica.regla("Saldo o riesgo por operación (R3)"))
    return {"evaluable": True, "accion": "COMPRAR", "modalidad": "INMEDIATA", "precio": precio, "cantidad": cantidad, "lote": None,
            "stop": stop, "meta": meta, "jugada": jugada["id"], "tecnica": suya, "motivo": f"Estrategia {jugada['nombre']}: compra a {pesos(precio)}, meta {pesos(meta)}, stop {pesos(stop)} "
                                    f"({texto} a 1).",
            "fundamentos": (escenario.get("fundamentos") or [])[:3]}


def _metas(escenario, lote, ancho):
    """La meta fijada al comprar y los niveles que la siguen; sin meta guardada, los niveles por encima del precio. Siempre por
    encima de lo que costó cada acción: la meta nunca es vender perdiendo."""
    unitario, meta = lote["costo"] / lote["cantidad"], lote.get("meta")
    if meta is not None and meta > unitario:
        return [meta] + [v for v in escenario.get("niveles_siguientes") or [] if v > meta * (1 + ancho)]
    return [v for v in escenario.get("niveles_siguientes") or [escenario.get("objetivo_precio")]
            if isinstance(v, int) and not isinstance(v, bool) and v > unitario]


def _venta(precio, cantidad, lote, motivo, escenario):
    return {"evaluable": True, "accion": "VENDER", "modalidad": "PROGRAMADA", "precio": precio, "cantidad": cantidad,
            "lote": lote["id"], "motivo": motivo, "tecnica": _meta_de(lote), "fundamentos": (escenario.get("fundamentos") or [])[:3]}


def _otra_venta(entrada, lote, menos=None):
    """Límite de la otra venta pendiente de este lote (la de la primera mitad o la del resto), o None."""
    return next((o["limite"] for o in (entrada.get("cartera") or {}).get("ordenes_pendientes") or []
                 if o.get("lado") == "VENTA" and o.get("limite") and o.get("id") != menos
                 and (o.get("lote") or {}).get("id") == lote["id"]), None)


def vender(entrada, escenario):
    lotes = entrada.get("lotes") or []
    if not lotes:
        return _esperar("No hay lote para vender.", tecnica.SIN_LOTE)
    lotes = [x for x in lotes if x.get("jugada") != "E5"]
    if not lotes:
        return _esperar("Se deja correr la suba: se vende cuando pierda la media que la sostiene (D6).", tecnica.es("Jugada media móvil", *NIVEL_1["E5"]))
    lote = min(lotes, key=lambda x: x["costo"] / x["cantidad"])
    metas, primera = _metas(escenario, lote, zona(entrada.get("config"))), _otra_venta(entrada, lote)
    if primera is not None:  # la mitad ya espera en el primer nivel: el resto va al siguiente
        metas = [v for v in metas if v > primera]
    if not metas:
        return _esperar("No hay un nivel por encima que marque dónde vender: se espera, con el stop puesto.", PROXIMO_NIVEL)
    entero = lote.get("comprada") or lote["cantidad"]
    mitad = (_parametros(entrada).get("vender_mitad_en_el_primer_nivel") and entero > 1 and lote.get("jugada") != "E8")
    faltan_primera = (entero + 1) // 2 - (entero - (lote.get("restante") or lote["cantidad"]))
    if primera is None and mitad and faltan_primera <= 0 and metas[0] == lote.get("meta"):
        metas = metas[1:]  # la primera mitad ya se vendió: no repetir la meta si falta el segundo nivel
        if not metas:
            return _esperar("La primera mitad ya se vendió: falta el siguiente nivel; se espera con el stop puesto (D4).", PROXIMO_NIVEL)
    cantidad, motivo = lote["cantidad"], f"Vende en el próximo nivel, {pesos(metas[0])}."
    if mitad and primera is None and faltan_primera > 0:
        cantidad = min(cantidad, faltan_primera)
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
            return {**_revision("CANCELAR", nueva.get("tecnica")), "motivo": "Ya no conviene: " + nueva["motivo"]}
        return nueva if not nueva.get("evaluable") else {**_revision("MANTENER", nueva.get("tecnica")), "motivo": "Se mantiene la compra: la estrategia se sigue cumpliendo."}
    lote, limite = orden.get("lote"), orden.get("limite")
    if not lote or not limite:
        return {**_revision("MANTENER", tecnica.EN_CAMINO), "motivo": "Se mantiene la venta: ya está en camino."}
    if lote.get("meta") is not None:
        return {**_revision("MANTENER", _meta_de(lote)), "motivo": "Se mantiene la venta: la meta se fijó al comprar."}
    metas, otra = _metas(escenario, lote, zona(entrada.get("config"))), _otra_venta(entrada, lote, orden["id"])
    if otra is not None and otra < limite:
        metas = [v for v in metas if v > otra]
    if not metas or abs(metas[0] - limite) <= limite * zona(entrada.get("config")):
        return {**_revision("MANTENER", _meta_de(lote)), "motivo": "Se mantiene la venta: su nivel prácticamente no cambió."}
    return {**_venta(metas[0], orden["cantidad"], lote, f"El nivel se movió: la venta pasa de {pesos(limite)} a {pesos(metas[0])}.",
                     escenario), "accion": "MODIFICAR"}


def venta_sin_objetivo(entrada):
    """Falta evidencia para un NUEVO nivel, no para conservar una orden o evaluar una meta persistida.
    Solo VENTA Aziz y ausencia de evidencia (no ERROR). La propuesta todavía pasa los controles comunes.
    """
    ultimo = entrada.get("ultimo")
    if entrada.get("intencion") != "VENTA" or type(ultimo) is not int or ultimo <= 0:
        return {"evaluable": False, "motivo": "No hay precio actual válido para evaluar la venta."}
    orden = entrada.get("revision")
    if orden:
        if orden.get("lado") != "VENTA":
            return {"evaluable": False, "motivo": "La orden en revisión no es una venta."}
        if (orden.get("lote") or {}).get("meta") is not None:
            return {**_revision("MANTENER", _meta_de(orden["lote"])), "motivo": "Se mantiene la venta: la meta se fijó al comprar. Falta un máximo nuevo, no la meta."}
        return {**_revision("MANTENER", PROXIMO_NIVEL), "motivo": "Se mantiene la venta pendiente: no hay evidencia de un nuevo nivel para modificarla."}
    # Sin máximo nuevo se evalúan solo las metas ya fijadas; E5 conserva su salida por la media.
    # Si un lote no tiene meta usable, no debe tapar a otro que sí la tenga.
    lotes = entrada.get("lotes") or []
    espera = None
    for lote in sorted((x for x in lotes if x["cantidad"] > 0), key=lambda x: x["costo"] / x["cantidad"]):
        meta = lote.get("meta")
        if lote.get("jugada") == "E5" or type(meta) is not int or meta <= lote["costo"] / lote["cantidad"]:
            continue
        propuesta = vender({**entrada, "lotes": [lote]}, {})
        if propuesta["accion"] == "VENDER":
            return propuesta
        espera = espera or propuesta
    if espera:
        return espera
    if lotes and all(x.get("jugada") == "E5" for x in lotes):
        return _esperar("Se deja correr la suba: se vende cuando pierda la media que la sostiene (D6).", tecnica.es("Jugada media móvil", *NIVEL_1["E5"]))
    return _esperar("No hay un nuevo nivel ni una meta guardada aplicable para vender: se espera, con el stop puesto.", PROXIMO_NIVEL)


def proponer(entrada):
    escenario = principal(entrada["proyeccion"])
    if entrada["proyeccion"].get("estado") == "ERROR":
        return {"evaluable": False, "motivo": "Falló nivel 2: no se sustituye su respuesta."}
    if entrada.get("ultimo") is None:
        return {"evaluable": False, "motivo": "Falta el precio actual."}
    if escenario is None or escenario.get("objetivo_precio") is None:
        if entrada["intencion"] == "VENTA":
            return venta_sin_objetivo(entrada)
        return {"evaluable": False, "motivo": "El nivel 2 no entregó un objetivo de precio; no hay con qué evaluar la entrada."}
    if entrada.get("revision"):
        return revisar(entrada)
    return comprar(entrada, escenario) if entrada["intencion"] == "COMPRA" else vender(entrada, escenario)
