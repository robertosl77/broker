"""Motor mecánico del nivel 3 con las reglas de Alexander Elder (decisión 191).

proponente_python.py deriva acá cuando la estrategia declara `nivel_3.modulo_mecanico: "elder"`.
- Compra (D1): con la hora subiendo y una caída en 10 minutos, una orden que espera a que el precio supere el máximo de la última barra
  (de 2 minutos en Real, decisión 262).
  Mientras la acción siga cayendo, la orden baja con ella; nunca sube (D2). Si la hora se da vuelta, se cancela (D3).
- Riesgo (R1): si cae al stop no puede perder más del 2 % de la cuenta, con las comisiones adentro.
- Agrega solo si lo que ya tiene no puede perder: el stop de cada lote llegó a su precio de compra (G1).
- Venta (D4): con el Estocástico en 70 o en la línea de arriba del canal. La frena la ganancia mínima de Parámetros, como a todas.
El stop, la hora dada vuelta y el fin de la rueda son ventas obligadas (salidas.py). El límite de pérdida del mes (R2), en decisor.py. Los límites
de dinero de Broker, en el nivel 4."""

from .. import tecnica, velas
from ..nivel2 import elder as lectura
from . import stop_elder
from .proponente import _esperar, _revision, entrada_revision, pesos, principal
from .proponente_python import _lotes_abiertos, _parametros, comisiones
from .salidas import barras_del_recorrido, fin_de_rueda

MAREA = tecnica.es("Marea de 60 minutos", "marea 60min")
SIN_TIEMPO = 6  # barras de 5 minutos: desde las 17:30 no se compra; a las 17:40 ya se vende todo


def _oscilador(escenario):
    return lectura.OSCILADORES.get(escenario.get("oscilador_principal"))


def _triple_pantalla(escenario):
    nombre = _oscilador(escenario)
    return tecnica.es("Triple pantalla" + (f" con {nombre}" if nombre else ""), "marea 60min",
                      f"{escenario.get('oscilador_principal')} 10min", "barra_previa 10min")


def _sin_senal(escenario):
    """Cuál de las tres pantallas falta."""
    if escenario.get("marea") != "SUBE":
        return MAREA
    if escenario.get("onda_activa") is False and (nombre := _oscilador(escenario)):
        return tecnica.es(f"{nombre} de 10 minutos", f"{escenario['oscilador_principal']} 10min")
    return _triple_pantalla(escenario)


def _toma_ganancia(escenario):
    """El oscilador o el canal: manda el oscilador si dio la señal, igual que en el nivel 2."""
    onda, nombre = (escenario.get("pantallas") or {}).get("onda") or {}, _oscilador(escenario)
    if nombre and onda.get("resultado") and lectura._senal(escenario["oscilador_principal"], onda["resultado"])[1]:
        return tecnica.es(f"{nombre} de 10 minutos", f"{escenario['oscilador_principal']} 10min")
    return tecnica.es("Canal de 10 minutos", "canal 10min")


def _cantidad(entrada, precio, stop, traza=None):
    """La máxima por compra, sin pasar del saldo (con la comisión) ni del riesgo por operación (R1)."""
    config = entrada.get("config") or {}
    cantidad, saldo = config.get("nivel3.cantidad_maxima_compra") or 1, (entrada.get("cartera") or {}).get("saldo_disponible")
    if traza is not None:
        traza["cantidad_maxima"] = cantidad
    if isinstance(saldo, int):
        compra, venta = comisiones(config)
        por_saldo = int(saldo // (precio * (1 + compra)))
        cantidad = min(cantidad, por_saldo)
        if traza is not None:
            traza["saldo"] = {"valor": saldo, "precio_con_comision": precio * (1 + compra),
                              "cantidad_maxima": por_saldo, "estado": "CUMPLE" if por_saldo >= 1 else "NO_CUMPLE"}
        riesgo = _parametros(entrada).get("riesgo_maximo_cuenta_pct")
        if riesgo:
            cuenta = saldo + sum(x["costo"] for x in _lotes_abiertos(entrada))
            perdida = precio * (1 + compra) - stop * (1 - venta)
            por_riesgo = int(cuenta * riesgo / 100 // perdida)
            cantidad = min(cantidad, por_riesgo)
            if traza is not None:
                traza["R1"] = {"cuenta_usada": cuenta, "riesgo_pct": riesgo, "perdida_por_unidad": perdida,
                               "cantidad_maxima": por_riesgo, "estado": "CUMPLE" if por_riesgo >= 1 else "NO_CUMPLE"}
    return cantidad


def _en_riesgo(entrada, comprobaciones=None):
    """Si algún lote abierto todavía puede terminar perdiendo: su stop está debajo de lo que costó."""
    barras = barras_del_recorrido(entrada.get("estrategia"), entrada.get("config"))
    pendientes = (entrada.get("cartera") or {}).get("ordenes_pendientes") or []
    for lote in [*(entrada.get("lotes") or []), *(o["lote"] for o in pendientes if o.get("lado") == "VENTA" and o.get("lote"))]:
        stop = stop_elder.vigente(lote, entrada.get("datos"), entrada["corte"], barras, None, velas.del_autor(entrada.get("estrategia")))
        # El mismo umbral de G1 que se usa para decidir (no es el equilibrio neto).
        umbral = lote.get("entrada") or lote["costo"] / lote["cantidad"] if stop is not None else None
        riesgo = stop is None or stop < umbral
        if comprobaciones is not None:
            comprobaciones.append({"lote": lote.get("id"), "stop_vigente": stop, "umbral_usado": umbral,
                                   "costo_total": lote.get("costo"), "cantidad": lote.get("cantidad"),
                                   "estado": "NO_CUMPLE" if riesgo else "CUMPLE"})
        if riesgo:
            return True
    return False


def _por_cantidad(traza):
    """Si no dejó comprar el saldo o el riesgo de la cuenta."""
    return tecnica.regla("Riesgo máximo por operación (R1)", "barra_previa 10min") if traza.get("saldo", {}).get("estado") == "CUMPLE" else tecnica.SALDO


def _orden(entrada, escenario, motivo, traza=None):
    traza = {} if traza is None else traza
    precio, stop = escenario["gatillo"], escenario["stop"]
    cantidad = _cantidad(entrada, precio, stop, traza)
    if cantidad < 1:
        return _esperar("No alcanza el saldo, o se arriesgaría más de lo permitido en una operación (R1).", _por_cantidad(traza))
    return {"evaluable": True, "accion": "COMPRAR", "modalidad": "AL_SUBIR", "precio": precio, "cantidad": cantidad, "lote": None, "stop": stop,
            "meta": None, "jugada": None, "motivo": motivo, "tecnica": _triple_pantalla(escenario), "fundamentos": (escenario.get("fundamentos") or [])[:3]}


def comprar(entrada, escenario):
    # Instrumentación: solo se registran las ramas que efectivamente se recorren.
    traza = {k: {"estado": "NO_EVALUADO"} for k in ("pendiente", "D1", "horario", "G1", "saldo", "R1")}

    def guardar(propuesta, determinante):
        return {**propuesta, "auditoria_reglas": traza, "regla_determinante": determinante}

    pendiente = any(o.get("lado") == "COMPRA" for o in (entrada.get("cartera") or {}).get("ordenes_pendientes") or [])
    traza["pendiente"] = {"estado": "NO_CUMPLE" if pendiente else "CUMPLE", "hay_compra_pendiente": pendiente}
    if pendiente:
        return guardar(_esperar("Ya hay una compra pendiente de esta empresa.", tecnica.PENDIENTE), "pendiente")
    senal = escenario.get("marea") == "SUBE" and escenario.get("activa") and escenario.get("gatillo")
    traza["D1"] = {"estado": "CUMPLE" if senal else "NO_CUMPLE", "marea": escenario.get("marea"),
                   "onda_activa": escenario.get("onda_activa"), "activa": escenario.get("activa"),
                   "gatillo": escenario.get("gatillo"), "precio_observado": entrada.get("ultimo")}
    if not senal:
        motivo = "marea" if escenario.get("marea") != "SUBE" else "onda" if escenario.get("onda_activa") is False else "D1"
        return guardar(_esperar(escenario.get("espera") or "No se cumplen las tres pantallas de Elder.", _sin_senal(escenario)), motivo)
    cerrar = _parametros(entrada).get("cerrar_en_el_dia")
    tarde = cerrar and fin_de_rueda(entrada["corte"], SIN_TIEMPO)
    traza["horario"] = {"estado": "NO_CUMPLE" if tarde else "CUMPLE" if cerrar else "NO_APLICA",
                        "cerrar_en_el_dia": cerrar, "barras_5min": SIN_TIEMPO}
    if tarde:
        return guardar(_esperar("Queda muy poca rueda: no alcanza el tiempo para comprar y vender en el día.", tecnica.HORARIO), "horario")
    lotes = []
    riesgo = _en_riesgo(entrada, lotes)
    traza["G1"] = {"estado": "NO_CUMPLE" if riesgo else "CUMPLE", "lotes_evaluados": lotes}
    if riesgo:
        return guardar(_esperar("Ya hay acciones de esta empresa que todavía pueden perder: Elder agrega recién cuando su stop llegó al precio de compra (G1).",
                                tecnica.regla("Agregar solo sin riesgo (G1)", "barra_previa 10min")), "G1")
    propuesta = _orden(entrada, escenario, f"Cayó y la hora sigue subiendo: compra si el precio sube hasta {pesos(escenario['gatillo'])} (ahora "
                       f"{pesos(entrada['ultimo'])}), con stop en {pesos(escenario['stop'])}.", traza)
    determinante = ("saldo" if traza["saldo"]["estado"] == "NO_CUMPLE" else "R1"
                    if traza["R1"]["estado"] == "NO_CUMPLE" else "cantidad") if propuesta["accion"] == "ESPERAR" else "D1"
    return guardar(propuesta, determinante)


def vender(entrada, escenario):
    lotes = entrada.get("lotes") or []
    if not lotes:
        return _esperar("No hay lote para vender.", tecnica.SIN_LOTE)
    lote, por_que = min(lotes, key=lambda x: x["costo"] / x["cantidad"]), escenario.get("tomar_ganancia")
    if not por_que:
        stop = stop_elder.vigente(lote, entrada.get("datos"), entrada["corte"], barras_del_recorrido(entrada.get("estrategia"), entrada.get("config")),
                                   None, velas.del_autor(entrada.get("estrategia")))
        if stop is None and escenario.get("marea") == "BAJA":  # sin stop guardado no rige la salida por hora en baja (salidas.py)
            return _esperar("La hora baja, pero esta compra no tiene un stop de Elder guardado: Broker no la vende por eso. Se conserva.",
                            tecnica.regla("Compra sin stop guardado"))
        return _esperar("Se conserva mientras la hora siga subiendo" + (f", con el stop en {pesos(stop)}." if stop is not None else "."), MAREA)
    return {"evaluable": True, "accion": "VENDER", "modalidad": "INMEDIATA", "precio": entrada["ultimo"], "cantidad": lote["cantidad"],
            "lote": lote["id"], "motivo": f"Toma la ganancia: {por_que}.", "tecnica": _toma_ganancia(escenario), "fundamentos": (escenario.get("fundamentos") or [])[:3]}


def revisar(entrada, escenario):
    orden = entrada["revision"]
    if orden["lado"] == "VENTA":
        return {**_revision("MANTENER", tecnica.EN_CAMINO), "motivo": "Se mantiene la venta: ya está en camino."}
    if orden.get("ejecutada"):
        return {**_revision("MANTENER", tecnica.EN_CAMINO), "motivo": "El precio ya llegó y se compró una parte: se completa el resto."}
    if orden["tipo"] != "AL_SUBIR":
        return {**_revision("CANCELAR", tecnica.regla("Orden de otra estrategia")), "motivo": "Esta orden era de otra estrategia: Elder compra cuando el precio sube, no cuando baja."}
    if escenario.get("marea") != "SUBE":
        return {**_revision("CANCELAR", MAREA), "motivo": "Ya no conviene: " + (escenario.get("espera") or "la hora dejó de subir.")}
    if _parametros(entrada).get("cerrar_en_el_dia") and fin_de_rueda(entrada["corte"], SIN_TIEMPO):
        return {**_revision("CANCELAR", tecnica.HORARIO), "motivo": "Ya no conviene: queda muy poca rueda para comprar y vender en el día."}
    if escenario["gatillo"] >= orden["limite"]:
        return {**_revision("MANTENER", _triple_pantalla(escenario)), "motivo": f"Se mantiene la orden: compra si el precio sube hasta {pesos(orden['limite'])}."}
    # con la plata que esta misma orden tiene reservada (decisión 175): si no, se cancelaría por falta de saldo
    nueva = _orden(entrada_revision(entrada), escenario, f"Siguió cayendo: la orden baja de {pesos(orden['limite'])} a {pesos(escenario['gatillo'])}, con stop en "
                                       f"{pesos(escenario['stop'])}.")
    if nueva["accion"] == "ESPERAR":
        return {**_revision("CANCELAR", nueva.get("tecnica")), "motivo": "Ya no conviene: " + nueva["motivo"]}
    return {**nueva, "accion": "MODIFICAR", "cantidad": min(nueva["cantidad"], orden["cantidad"])}


def proponer(entrada):
    escenario = principal(entrada["proyeccion"])
    if escenario is None or entrada.get("ultimo") is None:
        return {"evaluable": False, "motivo": "El nivel 2 no entregó una proyección; no hay con qué evaluar la entrada o la salida."}
    if entrada.get("revision"):
        return revisar(entrada, escenario)
    return comprar(entrada, escenario) if entrada["intencion"] == "COMPRA" else vender(entrada, escenario)
