"""Nivel 3: reúne los datos, pide la proyección al nivel 2, recibe la propuesta, aplica los controles de Python
y registra todo en el log central, incluida la espera. Nunca lanza.

Estado de la decisión (se registran por separado, como piden las bases):
  DECIDIDA      hubo evaluación; la acción puede ser COMPRAR, VENDER o ESPERAR (fundada)
  NO_EVALUABLE  evaluación imposible (evidencia insuficiente); impide la orden dependiente
  INTERRUMPIDA  falló una dependencia crítica (nivel 2); el nivel 4 detiene el corte
Con intermediario (el simulado) envía la orden aprobada. Con `revision` revisa una orden pendiente (I-029,
decisión 106): MANTENER, MODIFICAR (cancelación + orden nueva por el remanente, prevalidada por los controles
antes de cancelar) o CANCELAR."""

from .. import auditoria_operativa
from .. import central_log as log
from ..intermediario import simulado
from ..nivel2.proyector import PRECALCULADAS, calcular, proyectar
from ..strategies import label
from . import controles, noticias, salidas, tendencia_noticias
from .proponente import PROPONENTES, salida_prevista
from .proponente import principal as escenario_principal

PROPONENTE_ACTIVO = "mecanico"  # valor por defecto; el vigente sale del parámetro `nivel3.proponente`


def usa_noticias(config):
    """Solo un intérprete con IA lee noticias."""
    # Ollama express no las lee todavía (decisión 155 d): leer el grafo de una empresa tarda más que todo su análisis
    return config.get("nivel2.interprete") in ("ollama", "gemini")


def clave(simbolo, intencion, corte, revision_id=None):
    """Clave de una propuesta precalculada fuera de la transacción (misma idea que el nivel 2, decisión 77). La
    revisión de cada orden pendiente tiene su propia clave (decisión 106)."""
    return ("nivel3", simbolo, intencion, corte) + ((("revision", revision_id),) if revision_id is not None else ())


def firma(cartera, revision=None):
    """Lo que tiene que seguir igual para reutilizar una propuesta precalculada: lotes y órdenes pendientes (y,
    al revisar una orden, lo que le queda pendiente). El saldo puede cambiar (otra compra del corte lo reservó):
    eso lo vuelven a controlar los controles."""
    return (tuple(sorted((str(x["id"]), x["cantidad"]) for x in cartera.get("lotes") or [])),
            tuple(sorted(str(o.get("id")) for o in cartera.get("ordenes_pendientes") or [])),
            None if revision is None else (revision["id"], revision["cantidad"]))


def entrada_proponente(intencion, instrumento, corte, datos, proyeccion, cartera, estrategia, config, revision=None):
    return {"intencion": intencion, "ultimo": (datos.get("ultimo") or {}).get("precio"), "proyeccion": proyeccion,
            "lotes": cartera["lotes"], "salida_prevista": salida_prevista(escenario_principal(proyeccion)),
            "cartera": cartera, "config": config, "estrategia": estrategia, "datos": datos, "corte": corte,
            "instrumento": instrumento, "revision": revision}


def _venta_aziz_sin_objetivo(entrada):
    proy = entrada["proyeccion"]
    escenario = escenario_principal(proy)
    return (entrada["intencion"] == "VENTA"
            and ((entrada.get("estrategia") or {}).get("nivel_3") or {}).get("modulo_mecanico") == "aziz"
            and proy.get("estado") != "ERROR"
            and (proy.get("estado") == "INDETERMINADO" or not escenario or escenario.get("objetivo_precio") is None))


def proponer(nombre, entrada):
    """Llama al proponente sin tocar la base. Devuelve (propuesta, error o None)."""
    funcion, _ = PROPONENTES[nombre]
    try:
        if _venta_aziz_sin_objetivo(entrada):
            from .proponente_aziz import venta_sin_objetivo
            return venta_sin_objetivo(entrada), None
        return funcion(entrada), None
    except Exception as e:  # noqa: BLE001 - se informa como incidencia crítica (I-040)
        return None, f"{type(e).__name__}: {e}"


def _delta_por_unidad(estrategia):
    """El delta es de la estrategia (I-034): `configuracion.parametros.delta_minimo_neto_por_unidad`, centavos."""
    return ((estrategia.get("configuracion") or {}).get("parametros") or {}).get("delta_minimo_neto_por_unidad")


def decidir(c, account_id, *, intencion, instrumento, corte, datos, cartera, estrategia, config,
            day, mode, proponente=None, intermediario=None, run_id=None, revision=None):
    nombre = proponente or config.get("nivel3.proponente") or PROPONENTE_ACTIVO
    _, version = PROPONENTES[nombre]
    ident, ver = label(estrategia)
    simbolo = instrumento["simbolo"]
    tendencia = tendencia_noticias.vigente(c, account_id, simbolo, corte)
    base = {"intencion": intencion, "instrumento": simbolo, "corte": corte,
            "proponente": {"nombre": nombre, "version": version}, "estrategia": {"id": ident, "version": ver},
            "estado": None, "accion": None, "motivo": None, "propuesta_original": None,
            "cantidad_propuesta": None, "cantidad_validada": None, "precio_limite": None,
            "validacion": None, "vetos": [], "calculos": {}, "proyeccion": None, "configuracion": config,
            # decisión 187: a favor o en contra de la empresa; se muestra con cualquier autor y no cambia la decisión
            "tendencia_noticias": {k: v for k, v in tendencia.items() if k != "noticias"},
            "revision": None if revision is None else {k: revision.get(k) for k in ("id", "tipo", "limite", "cantidad", "enviada")}}

    def cerrar(decision, proy=None, severidad=None):
        origin = proy.get("registro_id") if proy else None
        decision["registro_id"] = log.record(c, account_id, day=day, mode=mode, level="3", component="nivel3", kind=log.DECISION,
                   cut=corte, symbol=simbolo, result=decision["estado"],
                   code=decision["vetos"][0]["codigo"] if decision["vetos"] else decision["salida_retenida"].get("codigo", "DELTA_PERDIDA_DIARIA") if decision.get("salida_retenida") else None,
                   reason=decision["motivo"], strategy=ident, strategy_version=ver, origin_id=origin,
                   severity=severidad, detail=decision)
        if run_id and not log.EN_SILENCIO.get():
            auditoria_operativa.guardar_decision(c, run_id, decision, proy, datos, cartera, estrategia)
        return decision

    ultimo = (datos.get("ultimo") or {}).get("precio")
    if intencion == "VENTA":  # decisión 127: el stop y el fin de la rueda no esperan una proyección
        a_salir = [revision["lote"]] if revision and revision.get("lote") else [] if revision else cartera["lotes"]
        balance = _balance(c, run_id, simbolo, corte, intermediario, cartera)
        forzada = salidas.obligada(estrategia, a_salir, ultimo, corte, datos, config, balance)
        if not forzada and (retenida := salidas.retenida(estrategia, a_salir, ultimo, corte, datos, config, balance)):
            base["salida_retenida"] = retenida
        if forzada and revision and revision["tipo"] == "INMEDIATA":
            forzada = {**forzada, "accion": "MANTENER", "motivo": "Se mantiene la venta inmediata: ya está en camino."}
        if forzada:
            base["propuesta_original"] = forzada
            if revision:
                forzada["accion"] = "MANTENER" if forzada["accion"] == "MANTENER" else "MODIFICAR"
                return _revisar(c, account_id, base, forzada, revision, None, cartera, estrategia, config, corte, ultimo,
                                intermediario, run_id, day, mode, ident, ver, simbolo, cerrar)
            return _controlar_y_enviar(c, account_id, base, forzada, None, cartera, estrategia, config, corte, ultimo,
                                       intermediario, run_id, day, mode, ident, ver, simbolo, cerrar)
    solicitud = {"intencion": intencion, "horizonte": "INTRADIA", "corte": corte,
                 "instrumento": instrumento, "datos": datos, "estrategia": estrategia}
    if usa_noticias(config):  # decisión 100: el nivel 3 reúne el subgrafo y el nivel 2 lo interpreta
        solicitud["noticias"], solicitud["noticias_ref"] = noticias.preparar(c, account_id, simbolo, corte, config)
    proy = proyectar(c, account_id, solicitud, day=day, mode=mode)
    principal = next((e for e in proy.get("escenarios") or [] if e.get("principal")), None)
    base["proyeccion"] = {"registro_id": proy.get("registro_id"), "estado": proy["estado"],
                          "interprete": proy["interprete"],
                          # valor estimado de la acción para esta intención (se muestra en el corte, decisión 83)
                          "objetivo": principal.get("objetivo_precio") if principal else None,
                          "direccion": principal.get("direccion") if principal else None,
                          "momento": principal.get("momento_objetivo") if principal else None,
                          "incertidumbre": principal.get("incertidumbre") if principal else None,
                          "fundamentos": (principal.get("fundamentos") or [])[:3] if principal else [],
                          "noticias": solicitud.get("noticias_ref"),
                          # decisión 121: recorrido previsto, para dibujar la hora siguiente y compararla con la realidad
                          "recorrido": principal.get("recorrido_temporal") if principal else None,
                          "interprete_nombre": (proy.get("interprete") or {}).get("nombre"),
                          "motivos": (principal.get("fundamentos") or [])[:6] if principal else [],
                          **({"rango_informativo": proy["rango_informativo"]} if "rango_informativo" in proy else {})}
    if proy["estado"] == "ERROR":
        base.update(estado="INTERRUMPIDA", motivo="Falló el nivel 2: " + (proy["motivo"] or ""),
                    incidencia_id=proy.get("incidencia_id"))
        return cerrar(base, proy)
    # Aziz: la gestión de una venta previa no depende de pronosticar un nivel nuevo.
    # Solo ausencia de evidencia (ERROR ya se registró arriba), con cualquier proponente;
    # no usar una propuesta precalculada que exigía el máximo. No cambia nuevas compras.
    entrada = entrada_proponente(intencion, instrumento, corte, datos, proy, cartera, estrategia, config, revision)
    venta_aziz_sin_objetivo = _venta_aziz_sin_objetivo(entrada)
    if proy["estado"] == "INDETERMINADO" and not venta_aziz_sin_objetivo:
        base.update(estado="NO_EVALUABLE", motivo=(base.get("salida_retenida") or {}).get("motivo") or
                    "El nivel 2 no pudo proyectar: " + (proy["motivo"] or "evidencia insuficiente."))
        return cerrar(base, proy)
    rid = revision["id"] if revision else None
    previa = (PRECALCULADAS.get() or {}).get(clave(simbolo, intencion, corte, rid)) if not proponente else None
    if venta_aziz_sin_objetivo:
        propuesta, error = proponer(nombre, entrada)
        base["proponente"]["resolucion"] = "aziz_meta_guardada_sin_objetivo_nuevo"
    elif previa and previa[0] == firma(cartera, revision):
        propuesta, error = previa[1], previa[2]
        base["proponente"]["precalculada"] = True
    else:  # sin precálculo, o la cartera cambió durante el corte: se propone en el momento
        propuesta, error = proponer(nombre, entrada)
    if error:  # el proponente falló o devolvió algo inadmisible: crítico, igual que el nivel 2 (I-040)
        incidencia = log.record(c, account_id, day=day, mode=mode, level="3", component="nivel3", kind=log.INCIDENCIA,
                                cut=corte, symbol=simbolo, result="ERROR", code="PROPONENTE_FALLO", severity="CRITICA",
                                reason=error, strategy=ident, strategy_version=ver,
                                origin_id=proy.get("registro_id"))
        base.update(estado="INTERRUMPIDA", motivo=f"Falló el proponente: {error}", incidencia_id=incidencia)
        return cerrar(base, proy)
    base["propuesta_original"] = propuesta
    if not propuesta.get("evaluable"):
        base.update(estado="NO_EVALUABLE", motivo=propuesta["motivo"])
        return cerrar(base, proy)
    if not revision and propuesta["accion"] == "ESPERAR" and base.get("salida_retenida"):
        propuesta = base["propuesta_original"] = {**propuesta, "motivo": base["salida_retenida"]["motivo"]}
    escenario = escenario_principal(proy)
    # decisión 85: el objetivo de COMPRA es el mínimo; la ganancia de una compra se mide contra la salida
    # prevista (el mayor precio del recorrido del nivel 2), no contra ese mínimo
    salida = (escenario or {}).get("objetivo_precio") if intencion == "VENTA" else salida_prevista(escenario)
    base["proyeccion"]["salida_prevista"] = salida if intencion == "COMPRA" else None
    if intencion == "COMPRA" and run_id and (limite := salidas.parametros(estrategia).get("perdida_maxima_mes_pct")) and (
            frenada := _mes_perdido(c, run_id, corte[:10], limite, config, propuesta)):
        propuesta = base["propuesta_original"] = frenada
    if revision:
        return _revisar(c, account_id, base, propuesta, revision, salida, cartera, estrategia, config, corte, ultimo,
                        intermediario, run_id, day, mode, ident, ver, simbolo, lambda d: cerrar(d, proy))
    if propuesta["accion"] == "COMPRAR" and salidas.parametros(estrategia).get("exigir_noticia"):  # decisión 187: Aziz, regla 7
        propuesta = base["propuesta_original"] = tendencia_noticias.exigir(
            propuesta, tendencia, datos, corte, tendencia_noticias.precios_inventados(c, mode, run_id, corte))
    if propuesta["accion"] == "COMPRAR" and salidas.parametros(estrategia).get("salida_en_stop"):
        propuesta = base["propuesta_original"] = {**propuesta, "stop": _stop(propuesta, solicitud, config)}
    return _controlar_y_enviar(c, account_id, base, propuesta, salida, cartera, estrategia, config, corte, ultimo,
                               intermediario, run_id, day, mode, ident, ver, simbolo, lambda d: cerrar(d, proy))


def _mes_perdido(c, run_id, dia, limite, config, propuesta):
    """Elder (E:47, pág. 260): con esa pérdida en el mes no se compra más hasta el mes siguiente. None si no llegó."""
    if propuesta["accion"] not in ("COMPRAR", "MODIFICAR", "MANTENER"):
        return None
    perdida = -simulado.resultado_del_mes(c, run_id, dia)
    if perdida <= 0 or perdida < limite / 100 * (simulado.patrimonio(c, run_id, config) + perdida):
        return None
    return {**propuesta, "accion": "ESPERAR" if propuesta["accion"] == "COMPRAR" else "CANCELAR", "cantidad": 0,
            "regla_determinante": "R2",
            "motivo": f"Este mes ya perdió el {limite:g} % de la cuenta: Elder no compra más hasta el mes que viene (R2)."}


def _stop(propuesta, solicitud, config):
    """El stop de la compra. Una IA propone sin él: se toma el del motor mecánico, el soporte más cercano (decisión 127)."""
    if propuesta.get("stop") is not None:
        return propuesta["stop"]
    salida, motivo, _ = calcular(solicitud, config, "mecanico")
    return None if motivo else (escenario_principal(salida) or {}).get("precio_invalidacion")


def _balance(c, run_id, simbolo, corte, intermediario, cartera):
    """Lo ganado o perdido hoy en la empresa con ventas confirmadas (decisión 216). None: no se conoce."""
    return simulado.resultado_del_dia_empresa(c, run_id, simbolo, corte[:10]) if run_id and intermediario else cartera.get("balance_empresa_dia")


def _controlar_y_enviar(c, account_id, base, propuesta, salida, cartera, estrategia, config, corte, ultimo,
                        intermediario, run_id, day, mode, ident, ver, simbolo, cerrar):
    """Una operación nueva: controles de Python, registro y, si corresponde, la orden."""
    balance = _balance(c, run_id, simbolo, corte, intermediario, cartera)
    veredicto = controles.controlar(
        propuesta, {"objetivo": salida, "saldo": cartera["saldo_disponible"],
                    "lotes": cartera["lotes"], "balance_empresa_dia": balance, "delta_por_unidad": _delta_por_unidad(estrategia),
                    "mercado_abierto": cartera.get("mercado_abierto", True),
                    "ordenes_pendientes": cartera.get("ordenes_pendientes", []), "dia": corte[:10], "tope": cartera.get("tope"),
                    "exige_stop": bool(salidas.parametros(estrategia).get("salida_en_stop"))}, config)
    vetada = veredicto["validacion"] == "VETADA"
    base.update(estado="DECIDIDA", accion="ESPERAR" if vetada else propuesta["accion"],
                motivo=(veredicto["vetos"][0]["motivo"] if vetada else " ".join(filter(None, (propuesta["motivo"], veredicto["calculos"].get("ajuste"))))),
                cantidad_propuesta=propuesta["cantidad"], cantidad_validada=veredicto["cantidad_validada"],
                precio_limite=propuesta["precio"], validacion=veredicto["validacion"],
                vetos=veredicto["vetos"], calculos=veredicto["calculos"])
    cerrar(base)
    if intermediario and base["accion"] in ("COMPRAR", "VENDER") and base["cantidad_validada"]:
        _enviar_orden(c, account_id, intermediario, run_id, base, corte, ultimo, config, day, mode, ident, ver, simbolo)
    return base


def _revisar(c, account_id, base, propuesta, revision, salida, cartera, estrategia, config, corte, ultimo,
             intermediario, run_id, day, mode, ident, ver, simbolo, cerrar):
    """Decisión 106. MODIFICAR se prevalida con los controles de siempre, como si la orden pendiente no existiera
    (su saldo reservado vuelve a estar disponible; una venta solo puede usar su lote). Si no pasa, la orden queda
    como está: no se cancela una orden válida para no poder reemplazarla. Si pasa: se cancela, se toma el
    remanente real y se envía la orden nueva por ese remanente como máximo (nunca se aumenta la cantidad)."""
    accion = propuesta["accion"]
    compra = revision["lado"] == "COMPRA"
    base.update(estado="DECIDIDA", accion=accion, motivo=propuesta["motivo"], validacion="APROBADA",
                cantidad_propuesta=propuesta.get("cantidad") or 0, cantidad_validada=0)
    if accion == "MODIFICAR":
        nueva = {**propuesta, "accion": "COMPRAR" if compra else "VENDER"}
        contexto = {"objetivo": salida, "delta_por_unidad": _delta_por_unidad(estrategia),
                    "saldo": cartera["saldo_disponible"] + ((revision.get("reservado") or 0) if compra else 0),
                    "lotes": cartera["lotes"] if compra else ([revision["lote"]] if revision.get("lote") else []),
                    "mercado_abierto": cartera.get("mercado_abierto", True), "dia": corte[:10], "tope": cartera.get("tope"),
                    "ordenes_pendientes": [o for o in cartera.get("ordenes_pendientes", []) if o.get("id") != revision["id"]]}
        contexto["balance_empresa_dia"] = _balance(c, run_id, simbolo, corte, intermediario, cartera)
        veredicto = controles.controlar(nueva, contexto, config)
        if veredicto["validacion"] == "VETADA":
            base.update(accion="MANTENER", validacion="VETADA", vetos=veredicto["vetos"], calculos=veredicto["calculos"],
                        motivo="Se mantiene la orden: el cambio propuesto no pasa los controles. " + veredicto["vetos"][0]["motivo"])
        else:
            base.update(cantidad_validada=min(veredicto["cantidad_validada"], revision["cantidad"]),
                        precio_limite=nueva["precio"], validacion=veredicto["validacion"], calculos=veredicto["calculos"])
    cerrar(base)
    if not intermediario or base["accion"] not in ("MODIFICAR", "CANCELAR"):
        return base
    stamp = f"{corte[:10]} {corte[11:16]}"
    restante = intermediario.cancelar(c, account_id, run_id, revision["id"], stamp, base["motivo"])
    base["orden_cancelada"] = revision["id"]
    log.record(c, account_id, day=day, mode=mode, level="3", component="nivel3", kind=log.ORDEN, cut=corte,
               symbol=simbolo, result="CANCELADA", origin_id=base["registro_id"], strategy=ident, strategy_version=ver,
               reason=f"{revision['lado']} cancelada; quedaban {restante}" + (" para reemplazar" if base["accion"] == "MODIFICAR" else ""),
               detail={"orden": revision["id"], "remanente": restante, "accion": base["accion"]})
    cantidad = min(base["cantidad_validada"], restante)
    if base["accion"] == "MODIFICAR" and cantidad > 0:
        base["cantidad_validada"] = cantidad
        _enviar_orden(c, account_id, intermediario, run_id, base, corte, ultimo, config, day, mode, ident, ver, simbolo,
                      reemplaza=revision["id"], lado=revision["lado"])
    return base


def _enviar_orden(c, account_id, intermediario, run_id, decision, corte, ultimo, config, day, mode, ident, ver, simbolo,
                  reemplaza=None, lado=None):
    """Solo con una decisión aprobada o ajustada: el intermediario reserva y recibe la orden; el nivel 3 la registra."""
    original = decision["propuesta_original"]
    orden = {"symbol": simbolo, "side": lado or ("COMPRA" if decision["accion"] == "COMPRAR" else "VENTA"),
             "kind": original["modalidad"], "limit_price": decision["precio_limite"],
             "qty": decision["cantidad_validada"], "lot_id": original.get("lote"), "reemplaza": reemplaza,
             "decision_id": decision["registro_id"], "stamp": f"{corte[:10]} {corte[11:16]}", "precio_referencia": ultimo,
             "stop": original.get("stop"), "meta": original.get("meta"), "jugada": original.get("jugada"),
             "piso": decision["calculos"].get("precio_minimo")}
    decision["orden_id"] = intermediario.enviar(c, account_id, run_id, orden, config)
    log.record(c, account_id, day=day, mode=mode, level="3", component="nivel3", kind=log.ORDEN, cut=corte,
               symbol=simbolo, result="ENVIADA", origin_id=decision["registro_id"], strategy=ident,
               strategy_version=ver, reason=f"{orden['side']} {orden['kind']} {orden['qty']} a {orden['limit_price']}",
               detail={"orden": decision["orden_id"], **{k: orden[k] for k in ("side", "kind", "limit_price", "qty", "lot_id", "reemplaza")}})
