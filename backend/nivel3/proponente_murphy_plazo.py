"""Motor mecánico del nivel 3 para Murphy en su plazo (decisión 285).

proponente_python.py deriva acá cuando la estrategia declara `nivel_3.modulo_mecanico: "murphy_plazo"`.
- Compra (D1): en la ruptura, apenas se puede operar; en el retroceso, una orden en ese precio que espera todo el día.
- Riesgo (R1): lo que puede dar la suba tiene que ser al menos 3 veces lo que se arriesga hasta el stop.
- Cantidad (R2): hasta el 10 % de la cuenta por operación, sin arriesgar más del 5 %.
- Una sola compra abierta por empresa (G1), y no vuelve a comprar el día en que salió.
- Venta (D2): la mitad al llegar a la meta; el resto sigue la tendencia.
El stop y el fin de la tendencia semanal son ventas obligadas (salidas.py). Los límites de dinero de Broker, en el nivel 4."""

from .. import costos, tecnica
from .proponente import _esperar, _revision, entrada_revision, pesos, principal
from .proponente_python import _lotes_abiertos, _parametros, comisiones
from .salidas import stop_de_murphy

META, UNA = tecnica.regla("Mitad en la meta (D2)"), tecnica.regla("Una sola compra abierta (G1)")
TRES_A_UNO, TAMANIO = tecnica.regla("Tres a uno (R1)", "ruptura_semanas 1D", "retroceso 1D"), tecnica.regla("Tamaño de la operación (R2)")


def _cantidad(entrada, precio, stop):
    """La máxima por compra, sin pasar del saldo ni de los porcentajes de la cuenta (R2)."""
    config, cartera, p = entrada.get("config") or {}, entrada.get("cartera") or {}, _parametros(entrada)
    cantidad, saldo = config.get("nivel3.cantidad_maxima_compra") or 1, cartera.get("saldo_disponible")
    if not isinstance(saldo, int):
        return cantidad
    cuenta, comision = cartera.get("patrimonio") or saldo, comisiones(config)[0]
    return min(cantidad, costos.alcanzan(saldo, precio, config), int(cuenta * p["capital_maximo_operacion_pct"] / 100 // (precio * (1 + comision))),
               int(cuenta * p["riesgo_maximo_cuenta_pct"] / 100 // (precio - stop)))


def comprar(entrada, escenario):
    compra = escenario.get("entrada")
    if any(o.get("lado") == "COMPRA" for o in (entrada.get("cartera") or {}).get("ordenes_pendientes") or []):
        return _esperar("Ya hay una compra pendiente de esta empresa.", tecnica.PENDIENTE)
    if len(_lotes_abiertos(entrada)) >= _parametros(entrada)["lotes_maximos"]:
        return _esperar("Ya hay una compra de esta empresa: se la acompaña mientras dure la tendencia.", UNA)
    if not compra:
        return _esperar(escenario.get("espera") or "No hay una ruptura ni un retroceso que comprar.", escenario.get("tecnica"))
    if (entrada.get("cartera") or {}).get("vendio_hoy"):
        return _esperar("Hoy ya se vendió esta empresa: no se vuelve a comprar hasta mañana.", tecnica.regla("No volver a entrar el mismo día"))
    precio, stop, veces = compra["precio"], compra["stop"], _parametros(entrada)["ratio_beneficio_riesgo_minimo"]
    if compra["recorrido"] is None or compra["recorrido"] < veces * (precio - stop):
        return _esperar(f"Se arriesgan {pesos(precio - stop)} por acción hasta el stop y la suba no promete {veces:g} veces eso (R1).", TRES_A_UNO)
    cantidad = _cantidad(entrada, precio, stop)
    if cantidad < 1:
        return _esperar("Una acción cuesta más de lo que se puede poner o arriesgar en una operación, o no alcanza el saldo.", TAMANIO)
    motivo = (f"Rompió el máximo de cuatro semanas: se compra a {pesos(precio)}" if compra["tipo"] == "RUPTURA" else
              f"Retrocedió hasta {pesos(precio)}: se compra" if compra["ya"] else
              f"Compra programada en {pesos(precio)}, si devuelve parte de la última suba")
    return {"evaluable": True, "accion": "COMPRAR", "modalidad": "INMEDIATA" if compra["ya"] else "PROGRAMADA", "precio": precio, "cantidad": cantidad,
            "lote": None, "stop": stop, "meta": compra["meta"], "jugada": None, "tecnica": escenario.get("tecnica"),
            "motivo": f"{motivo}, con stop en {pesos(stop)} y meta en {pesos(compra['meta'])}.", "fundamentos": (escenario.get("fundamentos") or [])[:3]}


def vender(entrada, escenario):
    lotes, precio = entrada.get("lotes") or [], entrada["ultimo"]
    if not lotes:
        return _esperar("No hay lote para vender.", tecnica.SIN_LOTE)
    for lote in lotes:
        if lote.get("meta") and precio >= lote["meta"] and lote.get("restante") == lote.get("comprada") == lote["cantidad"]:
            return {"evaluable": True, "accion": "VENDER", "modalidad": "INMEDIATA", "precio": precio, "cantidad": max(1, lote["cantidad"] // 2),
                    "lote": lote["id"], "tecnica": META, "motivo": f"Llegó a la meta de {pesos(lote['meta'])}: se vende la mitad y el resto sigue la tendencia.",
                    "fundamentos": (escenario.get("fundamentos") or [])[:3]}
    stop = stop_de_murphy(entrada["estrategia"], lotes[0], entrada["corte"], entrada["datos"], entrada.get("config")) if lotes[0].get("stop") is not None else None
    if escenario.get("tendencia") != "ALCISTA":  # una compra sin stop guardado no es de esta estrategia
        return _esperar(escenario["fundamentos"][0] + " Se conserva.", escenario.get("tecnica"))
    return _esperar("Se conserva mientras suba la tendencia semanal" + (f", con el stop en {pesos(stop)}." if stop is not None else "."), escenario.get("tecnica"))


def revisar(entrada):
    orden = entrada["revision"]
    if orden["lado"] == "VENTA":
        return {**_revision("MANTENER", tecnica.EN_CAMINO), "motivo": "Se mantiene la venta: ya está en camino."}
    nueva = proponer(entrada_revision(entrada))
    if not nueva.get("evaluable"):
        return nueva
    if nueva["accion"] == "ESPERAR":
        return {**_revision("CANCELAR", nueva.get("tecnica")), "motivo": "Ya no conviene: " + nueva["motivo"]}
    if orden.get("limite") is None or nueva["modalidad"] == "INMEDIATA" or nueva["precio"] == orden["limite"]:
        return {**_revision("MANTENER", nueva.get("tecnica")), "motivo": "Se mantiene la orden: su precio sigue valiendo."}
    return {**nueva, "accion": "MODIFICAR", "cantidad": min(nueva["cantidad"], orden["cantidad"]),
            "motivo": f"Se cambia la orden de {pesos(orden['limite'])} a {pesos(nueva['precio'])}: " + nueva["motivo"]}


def proponer(entrada):
    escenario = principal(entrada["proyeccion"])
    if escenario is None or entrada.get("ultimo") is None:
        return {"evaluable": False, "motivo": "El nivel 2 no entregó una lectura; no hay con qué evaluar la entrada o la salida."}
    if entrada.get("revision"):
        return revisar(entrada)
    return comprar(entrada, escenario) if entrada["intencion"] == "COMPRA" else vender(entrada, escenario)
