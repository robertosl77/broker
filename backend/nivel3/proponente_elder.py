"""Motor mecánico del nivel 3 con las reglas de Alexander Elder (decisión 191).

proponente_python.py deriva acá cuando la estrategia declara `nivel_3.modulo_mecanico: "elder"`.
- Compra (D1): con la hora subiendo y una caída en 10 minutos, una orden que espera a que el precio supere el máximo de la última barra.
  Mientras la acción siga cayendo, la orden baja con ella; nunca sube (D2). Si la hora se da vuelta, se cancela (D3).
- Riesgo (R1): si cae al stop no puede perder más del 2 % de la cuenta, con las comisiones adentro.
- Agrega solo si lo que ya tiene no puede perder: el stop de cada lote llegó a su precio de compra (G1).
- Venta (D4): con el Estocástico en 70 o en la línea de arriba del canal. La frena la ganancia mínima de Parámetros, como a todas.
El stop, la hora dada vuelta y el fin de la rueda son ventas obligadas (salidas.py). El límite de pérdida del mes (R2), en decisor.py."""

from . import stop_elder
from .proponente import _esperar, _revision, pesos, principal
from .proponente_python import _lotes_abiertos, _parametros, comisiones
from .salidas import barras_del_recorrido, fin_de_rueda

SIN_TIEMPO = 6  # barras de 5 minutos: desde las 17:30 no se compra; a las 17:40 ya se vende todo


def _cantidad(entrada, precio, stop):
    """La máxima por compra, sin pasar del saldo (con la comisión) ni del riesgo por operación (R1)."""
    config = entrada.get("config") or {}
    cantidad, saldo = config.get("nivel3.cantidad_maxima_compra") or 1, (entrada.get("cartera") or {}).get("saldo_disponible")
    if isinstance(saldo, int):
        compra, venta = comisiones(config)
        cantidad = min(cantidad, int(saldo // (precio * (1 + compra))))
        riesgo = _parametros(entrada).get("riesgo_maximo_cuenta_pct")
        if riesgo:
            cuenta = saldo + sum(x["costo"] for x in _lotes_abiertos(entrada))
            cantidad = min(cantidad, int(cuenta * riesgo / 100 // (precio * (1 + compra) - stop * (1 - venta))))
    return cantidad


def _en_riesgo(entrada):
    """Si algún lote abierto todavía puede terminar perdiendo: su stop está debajo de lo que costó."""
    barras = barras_del_recorrido(entrada.get("estrategia"), entrada.get("config"))
    pendientes = (entrada.get("cartera") or {}).get("ordenes_pendientes") or []
    for lote in [*(entrada.get("lotes") or []), *(o["lote"] for o in pendientes if o.get("lado") == "VENTA" and o.get("lote"))]:
        stop = stop_elder.vigente(lote, entrada.get("datos"), entrada["corte"], barras)
        if stop is None or stop < (lote.get("entrada") or lote["costo"] / lote["cantidad"]):
            return True
    return False


def _orden(entrada, escenario, motivo):
    precio, stop = escenario["gatillo"], escenario["stop"]
    cantidad = _cantidad(entrada, precio, stop)
    if cantidad < 1:
        return _esperar("No alcanza el saldo, o se arriesgaría más de lo permitido en una operación (R1).")
    return {"evaluable": True, "accion": "COMPRAR", "modalidad": "AL_SUBIR", "precio": precio, "cantidad": cantidad, "lote": None, "stop": stop,
            "meta": None, "jugada": None, "motivo": motivo, "fundamentos": (escenario.get("fundamentos") or [])[:3]}


def comprar(entrada, escenario):
    if any(o.get("lado") == "COMPRA" for o in (entrada.get("cartera") or {}).get("ordenes_pendientes") or []):
        return _esperar("Ya hay una compra pendiente de esta empresa.")
    if escenario.get("marea") != "SUBE" or not escenario.get("activa") or not escenario.get("gatillo"):
        return _esperar(escenario.get("espera") or "No se cumplen las tres pantallas de Elder.")
    if _parametros(entrada).get("cerrar_en_el_dia") and fin_de_rueda(entrada["corte"], SIN_TIEMPO):
        return _esperar("Queda muy poca rueda: no alcanza el tiempo para comprar y vender en el día.")
    if _en_riesgo(entrada):
        return _esperar("Ya hay acciones de esta empresa que todavía pueden perder: Elder agrega recién cuando su stop llegó al precio de compra (G1).")
    return _orden(entrada, escenario, f"Cayó y la hora sigue subiendo: compra si el precio sube hasta {pesos(escenario['gatillo'])} (ahora "
                                      f"{pesos(entrada['ultimo'])}), con stop en {pesos(escenario['stop'])}.")


def vender(entrada, escenario):
    lotes = entrada.get("lotes") or []
    if not lotes:
        return _esperar("No hay lote para vender.")
    lote, por_que = min(lotes, key=lambda x: x["costo"] / x["cantidad"]), escenario.get("tomar_ganancia")
    if not por_que:
        stop = stop_elder.vigente(lote, entrada.get("datos"), entrada["corte"], barras_del_recorrido(entrada.get("estrategia"), entrada.get("config")))
        return _esperar("Se conserva mientras la hora siga subiendo" + (f", con el stop en {pesos(stop)}." if stop is not None else "."))
    return {"evaluable": True, "accion": "VENDER", "modalidad": "INMEDIATA", "precio": entrada["ultimo"], "cantidad": lote["cantidad"],
            "lote": lote["id"], "motivo": f"Toma la ganancia: {por_que}.", "fundamentos": (escenario.get("fundamentos") or [])[:3]}


def revisar(entrada, escenario):
    orden = entrada["revision"]
    if orden["lado"] == "VENTA":
        return {**_revision("MANTENER"), "motivo": "Se mantiene la venta: ya está en camino."}
    if orden.get("ejecutada"):
        return {**_revision("MANTENER"), "motivo": "El precio ya llegó y se compró una parte: se completa el resto."}
    if orden["tipo"] != "AL_SUBIR":
        return {**_revision("CANCELAR"), "motivo": "Esta orden era de otra estrategia: Elder compra cuando el precio sube, no cuando baja."}
    if escenario.get("marea") != "SUBE":
        return {**_revision("CANCELAR"), "motivo": "Ya no conviene: " + (escenario.get("espera") or "la hora dejó de subir.")}
    if _parametros(entrada).get("cerrar_en_el_dia") and fin_de_rueda(entrada["corte"], SIN_TIEMPO):
        return {**_revision("CANCELAR"), "motivo": "Ya no conviene: queda muy poca rueda para comprar y vender en el día."}
    if escenario["gatillo"] >= orden["limite"]:
        return {**_revision("MANTENER"), "motivo": f"Se mantiene la orden: compra si el precio sube hasta {pesos(orden['limite'])}."}
    nueva = _orden(entrada, escenario, f"Siguió cayendo: la orden baja de {pesos(orden['limite'])} a {pesos(escenario['gatillo'])}, con stop en "
                                       f"{pesos(escenario['stop'])}.")
    if nueva["accion"] == "ESPERAR":
        return {**_revision("CANCELAR"), "motivo": "Ya no conviene: " + nueva["motivo"]}
    return {**nueva, "accion": "MODIFICAR", "cantidad": min(nueva["cantidad"], orden["cantidad"])}


def proponer(entrada):
    escenario = principal(entrada["proyeccion"])
    if escenario is None or entrada.get("ultimo") is None:
        return {"evaluable": False, "motivo": "El nivel 2 no entregó una proyección; no hay con qué evaluar la entrada o la salida."}
    if entrada.get("revision"):
        return revisar(entrada, escenario)
    return comprar(entrada, escenario) if entrada["intencion"] == "COMPRA" else vender(entrada, escenario)
