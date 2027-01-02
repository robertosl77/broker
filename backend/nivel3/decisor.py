"""Nivel 3 · la decisión del autor. Reúne los datos, pide la proyección al nivel 2 y devuelve lo que pide la estrategia: comprar,
vender o esperar, con su precio, su cantidad y su motivo. Nunca lanza.

No aprueba ni envía nada y no conoce los límites de dinero: eso es del nivel 4 (decisión 230).

Estado del pedido (se registran por separado, como piden las bases):
  None          hay un pedido para que el nivel 4 lo resuelva
  NO_EVALUABLE  evaluación imposible (evidencia insuficiente); impide la orden dependiente
  INTERRUMPIDA  falló una dependencia crítica (nivel 2 o el proponente); el barrido detiene el corte
Con `revision` el pedido es sobre una orden pendiente (I-029, decisión 106): MANTENER, MODIFICAR o CANCELAR."""

from .. import central_log as log
from .. import tecnica
from ..intermediario import simulado
from ..nivel1.ejecutor import recordar
from ..nivel2.proyector import PRECALCULADAS, calcular, proyectar
from ..strategies import label
from . import elder_comparador, elder_ia, espera, noticias, salidas, tendencia_noticias
from .proponente import MOTORES_IA, PROPONENTES, _esperar, salida_prevista
from .proponente import principal as escenario_principal

PROPONENTE_ACTIVO = "mecanico"  # valor por defecto; el vigente sale del parámetro `nivel3.proponente`


# Respaldo de la comparación mecánica; no es un selector según motor.
OSCILADOR_ELDER_TEMPORAL = elder_comparador.RESPALDO


def estrategia_proyeccion(estrategia, oscilador=OSCILADOR_ELDER_TEMPORAL):
    """Configuración de esta consulta, sin mutar la ficha ni los ajustes persistidos."""
    if (estrategia.get("nivel_2") or {}).get("modulo_mecanico") != "elder":
        return estrategia
    configuracion = estrategia.get("configuracion") or {}
    return {**estrategia, "configuracion": {**configuracion, "parametros": {
        **(configuracion.get("parametros") or {}), "oscilador_principal": oscilador}}}


def usa_noticias(config):
    """Solo un intérprete con IA lee noticias."""
    # Ollama express no las lee todavía (decisión 155 d): leer el grafo de una empresa tarda más que todo su análisis
    return config.get("nivel2.interprete") in ("ollama", "gemini")


def clave(simbolo, intencion, corte, revision_id=None, otro_autor=None):
    """Clave de una propuesta precalculada fuera de la transacción (misma idea que el nivel 2, decisión 77). La
    revisión de cada orden pendiente tiene su propia clave (decisión 106)."""
    return ("nivel3", simbolo, intencion, corte) + ((("revision", revision_id),) if revision_id is not None else ()) + (
        (("autor", otro_autor),) if otro_autor else ())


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


def abrir(c, account_id, *, intencion, instrumento, corte, estrategia, config, proponente=None, revision=None):
    """La ficha de la decisión, todavía sin resolver."""
    nombre = proponente or config.get("nivel3.proponente") or PROPONENTE_ACTIVO
    ident, ver = label(estrategia)
    tendencia = tendencia_noticias.vigente(c, account_id, instrumento["simbolo"], corte)
    return {"intencion": intencion, "instrumento": instrumento["simbolo"], "corte": corte,
            "proponente": {"nombre": nombre, "version": PROPONENTES[nombre][1]}, "estrategia": {"id": ident, "version": ver},
            "estado": None, "accion": None, "motivo": None, "propuesta_original": None,
            "cantidad_propuesta": None, "cantidad_validada": None, "precio_limite": None,
            "validacion": None, "vetos": [], "calculos": {}, "proyeccion": None, "configuracion": config,
            # decisión 187: a favor o en contra de la empresa; se muestra con cualquier autor y no cambia la decisión
            "tendencia_noticias": {k: v for k, v in tendencia.items() if k != "noticias"},
            "revision": None if revision is None else {k: revision.get(k) for k in ("id", "tipo", "limite", "cantidad", "enviada")}}, tendencia


def usa_comparador_elder(estrategia, config=None, nombre=None):
    """La segunda pantalla múltiple pertenece al autor, no al intérprete."""
    return ((estrategia.get("nivel_3") or {}).get("modulo_mecanico") == "elder"
            and "comparacion_min_muestras" in (estrategia.get("configuracion") or {}).get("parametros", {}))


def variantes_proyeccion(estrategia):
    from ..nivel2.elder import OSCILADORES
    return [estrategia_proyeccion(estrategia, onda) for onda in OSCILADORES] if usa_comparador_elder(estrategia) else [estrategia_proyeccion(estrategia)]


def evaluar_elder(c, solicitud, proyecciones, cartera, config, run_id, revision, nombre, *, registrar=True):
    """Construye las cuatro propuestas permitidas por el autor, sin seleccionar.
    En precálculo solo lee las muestras; nunca escribe una operación virtual.
    """
    estrategia, corte = solicitud["estrategia"], solicitud["corte"]
    minimo = estrategia["configuracion"]["parametros"]["comparacion_min_muestras"]
    firma_muestras = elder_comparador.contexto(c, run_id, corte, estrategia, {**config, "nivel3.proponente": nombre})
    fichas, resultados = [], []
    for proy, variante in proyecciones:
        oscilador = variante["configuracion"]["parametros"]["oscilador_principal"]
        entrada = entrada_proponente(solicitud["intencion"], solicitud["instrumento"], corte,
                                    solicitud["datos"], proy, cartera, variante, config, revision)
        # El Python del autor verifica las reglas y produce el candidato; la
        # selección económica NO se hace aquí ni se sustituye la IA elegida.
        propuesta, error = (proponer("mecanico", entrada) if proy["estado"] not in ("ERROR", "INDETERMINADO")
                            else (None, None))
        ficha = {"oscilador": oscilador, "registro_id": proy.get("registro_id"), "estado_n2": proy["estado"],
                 "motivo_n2": proy.get("motivo"), "escenario": escenario_principal(proy), "propuesta": propuesta,
                 "error": error, "elegible": False}
        if not revision and propuesta and propuesta.get("evaluable") and propuesta.get("accion") in ("COMPRAR", "VENDER"):
            ficha["respaldo_valido"] = True
            p = elder_comparador.plan(entrada, propuesta)
            ficha["plan"] = p
            if p and p["ganancia_potencial"] > 0 and p["perdida_potencial"] > 0:
                ficha["elegible"] = True
                # La IA usa las muestras cerradas antes de este corte: así
                # el precálculo y la decisión ven exactamente la misma evidencia.
                opciones = {"registrar": registrar, "antes_del_corte": True} if nombre in MOTORES_IA else {}
                ficha.update(elder_comparador.evidencia(c, run_id, firma_muestras, solicitud["instrumento"]["simbolo"],
                             solicitud["intencion"], oscilador, corte, p, minimo, **opciones))
                if not elder_comparador.alcance(corte):
                    ficha["esperanza_neta"] = None
                    ficha["motivo_muestra"] = "No queda una hora completa de rueda."
            else:
                ficha["motivo_no_elegible"] = "No hay potencial neto positivo y riesgo cuantificable con el rango y stop."
        elif not revision:
            ficha["motivo_no_elegible"] = (propuesta or {}).get("motivo") or proy.get("motivo") or error
        fichas.append(ficha)
        resultados.append((proy, variante, propuesta, error))
    return fichas, resultados, firma_muestras, minimo


def consulta_elder(fichas, solicitud, revision):
    return elder_ia.consulta(fichas, solicitud["intencion"], solicitud["corte"], solicitud["instrumento"]["simbolo"], bool(revision))


def interpretar_elder(nombre, config, datos):
    try:
        return elder_ia.elegir(nombre, config, datos), None
    except Exception as e:  # misma política crítica que cualquier proponente (I-040)
        return None, f"{type(e).__name__}: {e}"


def comparar_elder(c, account_id, base, solicitud, cartera, config, day, mode, run_id, revision):
    nombre = base["proponente"]["nombre"]
    proyecciones, evidencia_registrada = [], []
    with recordar():
        for variante in variantes_proyeccion(solicitud["estrategia"]):
            proy = proyectar(c, account_id, {**solicitud, "estrategia": variante}, day=day, mode=mode,
                            evidencia_registrada=evidencia_registrada)
            proyecciones.append((proy, variante))
    fichas, resultados, firma_muestras, minimo = evaluar_elder(c, solicitud, proyecciones, cartera, config, run_id, revision, nombre)
    critico = next((i for i, (p, _, _, error) in enumerate(resultados) if p["estado"] == "ERROR" or error), None)
    traza_ia, error_ia = None, None
    if critico is not None:
        i, motivo, esperar = critico, "Dependencia crítica fallida; se interrumpe el corte.", True
    elif nombre in MOTORES_IA:
        datos = consulta_elder(fichas, solicitud, revision)
        rid = revision["id"] if revision else None
        previa = (PRECALCULADAS.get() or {}).get(clave(base["instrumento"], base["intencion"], base["corte"], rid, cartera.get("otro_autor")))
        huella = elder_ia.firma(datos, nombre)
        if previa and previa[0] == "elder_ia" and previa[1] == huella:
            traza_ia, error_ia = previa[2:]
            base["proponente"]["precalculada"] = True
        else:
            traza_ia, error_ia = interpretar_elder(nombre, config, datos)
        if error_ia:
            i = next((j for j, f in enumerate(fichas) if f["estado_n2"] != "INDETERMINADO"), 0)
            motivo, esperar = "Falló la interpretación comparativa del motor: " + error_ia, True
        else:
            seleccion = traza_ia["seleccionada"]
            i = next((j for j, f in enumerate(fichas) if f["oscilador"] == seleccion),
                     next((j for j, f in enumerate(fichas) if f["estado_n2"] != "INDETERMINADO"), 0))
            motivo, esperar = traza_ia["motivo"], seleccion is None
    else:
        i, motivo, esperar = elder_comparador.elegir(fichas, revision=bool(revision))
    elder_comparador.descartar(fichas, i, motivo, esperar)
    if traza_ia:
        for f in fichas:
            f["resolucion"] = traza_ia["motivos"][f["oscilador"]]
    if critico is not None or error_ia:
        for f in fichas:
            f["resolucion"] = "Corte interrumpido: " + (f.get("error") or f.get("motivo_n2") or motivo)
    proy, variante, propuesta, error = resultados[i]
    base["comparacion_elder"] = {"version": elder_comparador.VERSION, "motor": nombre, "minimo_muestras": minimo,
        "horizonte_min": elder_comparador.seguimiento.HORIZONTE_MIN, "firma_muestras": firma_muestras,
        "seleccionada": None if esperar else fichas[i]["oscilador"], "referencia": fichas[i]["oscilador"],
        "motivo": motivo, "alternativas": fichas, **({"interpretacion": traza_ia} if traza_ia else {})}
    if error_ia:
        return proy, variante, None, error_ia
    if esperar and critico is None and proy["estado"] != "INDETERMINADO":
        if revision:  # sin propuesta evaluable, no convertir una revisión en ESPERAR
            propuesta = {"evaluable": False, "motivo": motivo}
        else:
            propuesta = _esperar(motivo + (" " + propuesta["motivo"] if propuesta and propuesta.get("accion") == "ESPERAR" else ""),
                                 (propuesta or {}).get("tecnica"))
    elif traza_ia and propuesta:
        propuesta = {**propuesta, "motivo": motivo + " " + propuesta.get("motivo", ""),
                     **({"ollama": traza_ia["meta"]} if traza_ia.get("meta") else {})}
    return proy, variante, propuesta, error


def pedir(c, account_id, base, tendencia, *, instrumento, datos, cartera, estrategia, config, day, mode, proponente=None,
          run_id=None, revision=None):
    """Completa la ficha con la proyección y lo que pide el autor en `propuesta_original`. Devuelve (proyección, salida prevista).
    Si no hay pedido posible deja el `estado` puesto."""
    intencion, corte, simbolo, nombre = base["intencion"], base["corte"], base["instrumento"], base["proponente"]["nombre"]
    ident, ver = base["estrategia"]["id"], base["estrategia"]["version"]
    estrategia = estrategia_proyeccion(estrategia)
    solicitud = {"intencion": intencion, "horizonte": "INTRADIA", "corte": corte,
                 "instrumento": instrumento, "datos": datos, "estrategia": estrategia, "otro_autor": cartera.get("otro_autor")}
    if usa_noticias(config):  # decisión 100: el nivel 3 reúne el subgrafo y el nivel 2 lo interpreta
        solicitud["noticias"], solicitud["noticias_ref"] = noticias.preparar(c, account_id, simbolo, corte, config)
    comparar = usa_comparador_elder(estrategia, config, nombre)
    if comparar:
        proy, estrategia, propuesta, error = comparar_elder(c, account_id, base, solicitud, cartera, config, day, mode, run_id, revision)
        solicitud["estrategia"] = estrategia
    else:
        with recordar():
            proy = proyectar(c, account_id, solicitud, day=day, mode=mode)
    principal = next((e for e in proy.get("escenarios") or [] if e.get("principal")), None)
    base["proyeccion"] = {"registro_id": proy.get("registro_id"), "estado": proy["estado"],
                          "interprete": proy["interprete"],
                          **({"oscilador_principal": estrategia["configuracion"]["parametros"]["oscilador_principal"]}
                             if (estrategia.get("nivel_2") or {}).get("modulo_mecanico") == "elder" else {}),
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
        return proy, None
    # Aziz: la gestión de una venta previa no depende de pronosticar un nivel nuevo.
    # Solo ausencia de evidencia (ERROR ya se registró arriba), con cualquier proponente;
    # no usar una propuesta precalculada que exigía el máximo. No cambia nuevas compras.
    entrada = entrada_proponente(intencion, instrumento, corte, datos, proy, cartera, estrategia, config, revision)
    venta_aziz_sin_objetivo = _venta_aziz_sin_objetivo(entrada)
    if proy["estado"] == "INDETERMINADO" and not venta_aziz_sin_objetivo:
        base.update(estado="NO_EVALUABLE", motivo="El nivel 2 no pudo proyectar: " + (proy["motivo"] or "evidencia insuficiente."))
        return proy, None
    rid = revision["id"] if revision else None
    previa = (PRECALCULADAS.get() or {}).get(clave(simbolo, intencion, corte, rid, cartera.get("otro_autor"))) if not proponente else None
    if comparar:
        pass  # La propuesta original ya fue evaluada en la comparación.
    elif venta_aziz_sin_objetivo:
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
        return proy, None
    base["propuesta_original"] = propuesta
    if not propuesta.get("evaluable"):
        base.update(estado="NO_EVALUABLE", motivo=propuesta["motivo"])
        return proy, None
    escenario = escenario_principal(proy)
    # decisión 85: el objetivo de COMPRA es el mínimo; la ganancia de una compra se mide contra la salida
    # prevista (el mayor precio del recorrido del nivel 2), no contra ese mínimo
    salida = (escenario or {}).get("objetivo_precio") if intencion == "VENTA" else salida_prevista(escenario)
    if salida is not None and intencion == "COMPRA" and (rango := escenario.get("rango_proyectado")):
        salida = min(salida, rango["maximo"])  # decisión 309: el máximo que se muestra como proyección del día, no el borde del canal
    base["proyeccion"]["salida_prevista"] = salida if intencion == "COMPRA" else None
    if intencion == "COMPRA" and run_id and (limite := salidas.parametros(estrategia).get("perdida_maxima_mes_pct")) and (
            frenada := _mes_perdido(c, run_id, corte[:10], limite, config, propuesta)):
        propuesta = base["propuesta_original"] = frenada
    if revision:
        return proy, salida
    if propuesta["accion"] == "COMPRAR":
        propuesta = base["propuesta_original"] = espera.exigir(propuesta, estrategia, corte)
    if propuesta["accion"] == "COMPRAR" and salidas.parametros(estrategia).get("exigir_noticia"):  # decisión 187: Aziz, regla 7
        propuesta = base["propuesta_original"] = tendencia_noticias.exigir(
            propuesta, tendencia, datos, corte, tendencia_noticias.precios_inventados(c, mode, run_id, corte))
    if propuesta["accion"] == "COMPRAR" and salidas.parametros(estrategia).get("salida_en_stop"):
        propuesta = base["propuesta_original"] = {**propuesta, "stop": _stop(propuesta, solicitud, config)}
    return proy, salida


def con_otros_lotes(pedido, base, proy, instrumento, datos, cartera, estrategia, config):
    """Qué vendería el autor si solo tuviera esos lotes, con la misma proyección. A una IA no se la consulta de nuevo: vale lo que ya
    contestó, para el lote que sigue. Un proponente que falla no vende nada."""
    nombre = base["proponente"]["nombre"]
    if nombre in MOTORES_IA:
        lote = min(cartera["lotes"], key=lambda x: x["costo"] / x["cantidad"])
        return {**pedido, "lote": lote["id"], "cantidad": lote["cantidad"]}
    propuesta, error = proponer(nombre, entrada_proponente("VENTA", instrumento, base["corte"], datos, proy, cartera, estrategia, config))
    return {"evaluable": False} if error else propuesta


def _mes_perdido(c, run_id, dia, limite, config, propuesta):
    """Elder (E:47, pág. 260): con esa pérdida en el mes no se compra más hasta el mes siguiente. None si no llegó."""
    if propuesta["accion"] not in ("COMPRAR", "MODIFICAR", "MANTENER"):
        return None
    perdida = -simulado.resultado_del_mes(c, run_id, dia)
    if perdida <= 0 or perdida < limite / 100 * (simulado.patrimonio(c, run_id, config) + perdida):
        return None
    return {**propuesta, "accion": "ESPERAR" if propuesta["accion"] == "COMPRAR" else "CANCELAR", "cantidad": 0,
            "regla_determinante": "R2", "tecnica": tecnica.regla("Pérdida máxima del mes (R2)"),
            "motivo": f"Este mes ya perdió el {limite:g} % de la cuenta: Elder no compra más hasta el mes que viene (R2)."}


def _stop(propuesta, solicitud, config):
    """El stop de la compra. Una IA propone sin él: se toma el del motor mecánico, el soporte más cercano (decisión 127)."""
    if propuesta.get("stop") is not None:
        return propuesta["stop"]
    salida, motivo, _ = calcular(solicitud, config, "mecanico")
    return None if motivo else (escenario_principal(salida) or {}).get("precio_invalidacion")
