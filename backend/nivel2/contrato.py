"""Contrato del nivel 2 (decisión 63, pendiente de validación).

Solicitud (la arma el nivel 3 o, hasta que exista, el ciclo del corte):
  {"intencion": COMPRA|VENTA, "horizonte": "INTRADIA", "corte": ISO, "instrumento": {...},
   "datos": <mismo formato de datos del nivel 1>, "estrategia": <JSON de la estrategia vigente>}
Respuesta:
  {"estado": COMPLETO|PARCIAL|INDETERMINADO|ERROR, "motivo", "intencion", "horizonte", "corte",
   "instrumento", "estrategia": {id, version}, "interprete": {nombre, version},
   "insumos": {"usados": [...], "ausentes": [...]},
   "escenarios": [{id, principal, direccion, recorrido_temporal[{hora, precio, tipo}],
                   objetivo_precio, momento_objetivo, incertidumbre, fundamentos, invalidacion,
                   referencias_evidencia}]}
No se inventan alternativas, horarios, probabilidades ni extremos: lo que no se puede sustentar va nulo.
Elder mecánico puede agregar al escenario `rango_proyectado`, con ambos extremos al cierre
sin orden temporal y su comparador simétrico; no sustituye las pantallas ni el objetivo legado.
"""

INTENCIONES = ("COMPRA", "VENTA")
ESTADOS = ("COMPLETO", "PARCIAL", "INDETERMINADO", "ERROR")
DIRECCIONES = ("ALCISTA", "BAJISTA", "NEUTRA", "INDETERMINADA")
CLAVES_ESCENARIO = ("id", "principal", "direccion", "recorrido_temporal", "objetivo_precio",
                    "momento_objetivo", "incertidumbre", "fundamentos", "invalidacion",
                    "referencias_evidencia")


def validar_salida_generica(salida, solicitud):
    """Devuelve None si la salida del intérprete es admisible o el motivo si no lo es."""
    if not isinstance(salida, dict):
        return "La salida no es un objeto JSON."
    if salida.get("estado") not in ESTADOS[:3]:
        return "Estado ausente o inválido."
    if salida.get("intencion") != solicitud["intencion"] or salida.get("horizonte") != solicitud["horizonte"]:
        return "La intención o el horizonte no coinciden con lo pedido."
    escenarios = salida.get("escenarios")
    if not isinstance(escenarios, list):
        return "Faltan los escenarios."
    if salida["estado"] != "INDETERMINADO" and not escenarios:
        return "Un estado distinto de INDETERMINADO exige al menos un escenario."
    if escenarios and sum(1 for e in escenarios if isinstance(e, dict) and e.get("principal") is True) != 1:
        return "Debe haber exactamente un escenario principal."
    ids = set()
    for e in escenarios:
        if not isinstance(e, dict) or any(k not in e for k in CLAVES_ESCENARIO):
            return "Un escenario no tiene todos los campos del contrato."
        if "probabilidad" in e:
            return "No se admiten probabilidades sin validar."
        if e["id"] in ids:
            return "Hay escenarios con el mismo identificador."
        ids.add(e["id"])
        if e["direccion"] not in DIRECCIONES:
            return "Dirección inválida."
        if e["objetivo_precio"] is not None and (
            isinstance(e["objetivo_precio"], bool) or not isinstance(e["objetivo_precio"], int)
        ):
            return "El objetivo de precio debe ser un importe entero en centavos o nulo."
        puntos = e["recorrido_temporal"]
        if not isinstance(puntos, list) or not puntos:
            return "El recorrido temporal está vacío."
        for p in puntos:
            if not isinstance(p, dict) or (p.get("precio") is None and p.get("rango") is None):
                return "Cada punto del recorrido necesita un precio o un rango."
    return None


def validar_salida(salida, solicitud):
    """Contrato común más requisitos propios del autor, sin afectar otras estrategias."""
    error = validar_salida_generica(salida, solicitud)
    if error:
        return error
    from . import elder
    if elder.es_elder(solicitud):
        return _validar_elder(salida, solicitud)
    modulo = (solicitud.get("estrategia", {}).get("nivel_2") or {}).get("modulo_mecanico") or solicitud.get("modulo")
    if modulo == "aziz" and "rango_informativo" in salida:
        return _validar_rango_aziz(salida["rango_informativo"], solicitud)
    return None


def _validar_rango_aziz(rango, solicitud):
    if not isinstance(rango, dict):
        return "Rango informativo Aziz inválido."
    if rango.get("estado") == "NO_DISPONIBLE":
        if not isinstance(rango.get("motivo"), str) or not rango["motivo"] or any(rango.get(k) is not None for k in ("minimo", "maximo")):
            return "Rango Aziz no disponible con extremos o sin motivo."
        return None
    ultimo = ((solicitud.get("datos") or {}).get("ultimo") or solicitud.get("ultimo") or {}).get("precio")
    def precio(v):
        return type(v) is int and v > 0
    if (rango.get("estado") != "COMPLETO" or not precio(ultimo)
            or rango.get("fuente") not in ("histórica a esta hora", "volatilidad (sin historia suficiente)")
            or not precio(rango.get("barras_restantes"))
            or not all(precio(rango.get(k)) for k in ("minimo", "maximo", "piso_alcance", "techo_alcance"))):
        return "Rango Aziz incompleto o de fuente inválida."
    piso, techo = rango["piso_alcance"], rango["techo_alcance"]
    soporte, resistencia = rango.get("soporte_referencia"), rango.get("resistencia_referencia")
    if (not piso <= ultimo <= techo
            or soporte is not None and (not precio(soporte) or soporte >= ultimo)
            or resistencia is not None and (not precio(resistencia) or resistencia <= ultimo)
            or rango["minimo"] != (max(piso, soporte) if soporte is not None else piso)
            or rango["maximo"] != (min(techo, resistencia) if resistencia is not None else techo)):
        return "Rango Aziz incoherente con el precio y las referencias."
    return None


def _validar_elder(salida, solicitud):
    from . import elder
    if salida["estado"] == "INDETERMINADO":
        return "Elder indeterminado no debe entregar escenarios." if salida["escenarios"] else None
    requeridos = ("marea", "onda_activa", "activa", "gatillo", "stop", "tomar_ganancia", "oscilador_principal",
                  "pantallas", "estado_pantallas", "faltantes_pantallas", "estado_salida_discrecional", "faltantes_salida",
                  "origen_pantallas", "canal_referencia",
                  "estado_proyeccion", "origen_proyeccion", "motivo_proyeccion",
                  "referencias_proyeccion", "referencias_informativas", "precio_invalidacion")
    compra = solicitud["intencion"] == "COMPRA"
    parametros = ((solicitud.get("estrategia") or {}).get("configuracion") or {}).get("parametros") or solicitud.get("parametros") or {}
    solicitado = elder.oscilador_elegido({"parametros": parametros})

    for e in salida["escenarios"]:
        if any(k not in e for k in requeridos):
            return "Faltan campos específicos del contrato Elder."
        if e["origen_pantallas"] != "mecanico" or type(e["activa"]) is not bool or type(e["onda_activa"]) is not bool:
            return "Las pantallas Elder deben ser determinísticas y sus puertas booleanas."
        if e["marea"] not in (None, "SUBE", "BAJA", "PLANA") or e["oscilador_principal"] not in elder.OSCILADORES:
            return "Marea u oscilador Elder inválidos."
        if e["oscilador_principal"] != solicitado:
            return "La respuesta Elder no corresponde al oscilador solicitado."
        if e["direccion"] != elder.SENTIDO.get(e["marea"], "INDETERMINADA"):
            return "La dirección operativa no coincide con la marea Elder."
        pantallas = e["pantallas"]
        if not isinstance(pantallas, dict) or not all(k in pantallas for k in ("marea", "onda", "alternativas", "entrada")):
            return "Faltan pantallas Elder."
        marea, onda, alternativas, previa = (pantallas[k] for k in ("marea", "onda", "alternativas", "entrada"))
        if marea is not None and not isinstance(marea, dict):
            return "Lectura de marea inválida."
        if (marea or {}).get("marea") != e["marea"]:
            return "Marea incoherente con su lectura."
        if not isinstance(onda, dict) or "resultado" not in onda or onda.get("tecnica") != e["oscilador_principal"]:
            return "Onda Elder incoherente con la alternativa elegida."
        if not isinstance(alternativas, dict) or set(alternativas) != set(elder.OSCILADORES) - {e["oscilador_principal"]}:
            return "Alternativas de onda Elder incoherentes."
        if onda["resultado"] is not None and not isinstance(onda["resultado"], dict):
            return "Lectura del oscilador Elder inválida."
        try:
            retroceso, venta, _ = elder._senal(e["oscilador_principal"], onda["resultado"])
        except (KeyError, TypeError, ValueError, AttributeError):
            return "Lectura incompleta del oscilador Elder."
        if e["onda_activa"] != bool(retroceso):
            return "La onda Elder no coincide con la señal seleccionada."
        if previa is not None:
            if not isinstance(previa, dict) or not elder._precio(e["gatillo"]) or not elder._precio(e["stop"]) or e["stop"] >= e["gatillo"]:
                return "Gatillo o stop Elder inválidos."
            if previa.get("gatillo") != e["gatillo"] or previa.get("stop") != e["stop"]:
                return "Gatillo/stop no provienen de la barra previa."
        elif compra or e["gatillo"] is not None or e["stop"] is not None:
            return "Sin barra previa válida no se puede entregar un escenario de compra Elder."
        if e["precio_invalidacion"] != e["stop"]:
            return "La invalidación de precio Elder debe coincidir con el stop técnico."
        puerta = bool(compra and e["marea"] == "SUBE" and e["onda_activa"] and previa)
        if e["activa"] != puerta or (compra and not puerta and not e.get("espera")):
            return "Puerta operativa Elder incompatible con las tres pantallas."
        if e["tomar_ganancia"] is not None and (compra or not isinstance(e["tomar_ganancia"], str) or not e["tomar_ganancia"]):
            return "Señal de salida discrecional Elder inválida."
        canal = e["canal_referencia"]
        if canal is not None and (not isinstance(canal, dict) or not elder._precio(canal.get("abajo")) or
                                  not elder._precio(canal.get("arriba")) or canal["abajo"] > canal["arriba"]):
            return "Canal de referencia Elder inválido."
        # Verificar el motivo de salida contra el oscilador y la pared superior, no una propuesta de IA.
        if not compra:
            ultimo = ((solicitud.get("datos") or {}).get("ultimo") or solicitud.get("ultimo") or {}).get("precio")
            esperado = bool(venta or (canal and elder._precio(ultimo) and ultimo >= canal["arriba"]))
            if bool(e["tomar_ganancia"]) != esperado:
                return "Salida discrecional Elder no respaldada por el oscilador o el canal."
        faltan = e["faltantes_pantallas"]
        if not isinstance(faltan, list) or not all(isinstance(x, str) and x for x in faltan):
            return "Faltantes Elder inválidos."
        incompletas = marea is None or onda["resultado"] is None or previa is None
        if bool(faltan) != incompletas or e["estado_pantallas"] != ("PARCIAL" if incompletas else "COMPLETO"):
            return "Estado de cobertura de las pantallas Elder incoherente."
        falta_salida = not compra and not e["tomar_ganancia"] and (canal is None or onda["resultado"] is None)
        fs = e["faltantes_salida"]
        if not isinstance(fs, list) or not all(isinstance(x, str) and x for x in fs) or bool(fs) != falta_salida:
            return "Cobertura de salida discrecional Elder incoherente."
        if e["estado_salida_discrecional"] != ("NO_APLICA" if compra else "PARCIAL" if falta_salida else "COMPLETO"):
            return "Estado de salida discrecional Elder incoherente."
        for clave in ("referencias_evidencia", "referencias_proyeccion", "referencias_informativas"):
            if not isinstance(e[clave], list) or any(not isinstance(r, dict) or not isinstance(r.get("tecnica"), str)
                                                   or not isinstance(r.get("marco"), str) for r in e[clave]):
                return "Referencias Elder inválidas."
        if any(r["tecnica"] in alternativas for r in e["referencias_evidencia"]):
            return "Un oscilador alternativo no puede ser evidencia decisiva de Elder."
        if e["estado_proyeccion"] == "NO_DISPONIBLE":
            if e["objetivo_precio"] is not None or e["momento_objetivo"] is not None or len(e["recorrido_temporal"]) != 1 or e["origen_proyeccion"] is not None or not e["motivo_proyeccion"]:
                return "No se permite inventar una trayectoria Elder sin proyección."
        elif e["estado_proyeccion"] not in ("COMPLETO", "PARCIAL") or not elder._precio(e["objetivo_precio"]) or not e["momento_objetivo"] or len(e["recorrido_temporal"]) < 2 or e["origen_proyeccion"] not in ("mecanico", "ollama", "gemini", "ollama_express"):
            return "Estado de pronóstico Elder inválido."
        if "rango_proyectado" in e:
            r = e["rango_proyectado"]
            ultimo = ((solicitud.get("datos") or {}).get("ultimo") or solicitud.get("ultimo") or {}).get("precio")
            if e["origen_proyeccion"] != "mecanico" or e["estado_proyeccion"] != "COMPLETO" or not canal or not elder._precio(ultimo):
                return "Rango al cierre Elder sin pronóstico mecánico o canal válido."
            if (not isinstance(r, dict) or type(r.get("sesgo")) not in (int, float)
                    or r["sesgo"] not in (-elder.SESGO_ALCANCE, 0, elder.SESGO_ALCANCE)):
                return "Sesgo del rango Elder inválido."
            if (r["sesgo"] > 0 and e["marea"] != "SUBE") or (r["sesgo"] < 0 and e["marea"] != "BAJA"):
                return "Sesgo del rango Elder incompatible con la marea."
            for rr in (r, r.get("simetrico")):
                if (not isinstance(rr, dict) or not all(elder._precio(rr.get(k)) for k in
                        ("minimo", "maximo", "piso_alcance", "techo_alcance"))
                        or not rr["piso_alcance"] <= ultimo <= rr["techo_alcance"]
                        or rr["minimo"] != max(min(canal["abajo"], ultimo), rr["piso_alcance"])
                        or rr["maximo"] != min(max(canal["arriba"], ultimo), rr["techo_alcance"])):
                    return "Rango Elder incompatible con precio, alcance o canal."
        if e["principal"]:
            estado_esperado = "COMPLETO" if e["estado_pantallas"] == e["estado_proyeccion"] == "COMPLETO" and not falta_salida else "PARCIAL"
            if salida["estado"] != estado_esperado:
                return "Estado general Elder incoherente con pantallas y pronóstico."
    return None
