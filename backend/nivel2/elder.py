"""Triple pantalla de Elder (E:43), adaptada a marcos de 60 y 10 minutos.
La marea seleccionada filtra la compra, un único oscilador elegido identifica
el retroceso y la tercera pantalla fija el gatillo. Las alternativas no son
votos ni sustituyen a la marea. El canal conserva su papel técnico/proyectivo.
El Nivel 3 sigue recibiendo marea/gatillo/stop/activa/tomar_ganancia sin cambios.
"""

from copy import deepcopy
from datetime import datetime, timedelta
from math import exp, isfinite, log, sqrt

from . import python as base

NOMBRE = "elder"
SENTIDO = {"SUBE": "ALCISTA", "BAJA": "BAJISTA", "PLANA": "NEUTRA"}


def _coma(x):
    return f"{x:g}".replace(".", ",")


def _potencia(valor):
    return ("-" if valor < 0 else "") + base.pesos(abs(valor))


def _de_la_marea(marea):
    if not marea:
        return "Faltan ruedas anteriores para saber si el gráfico de una hora sube: Elder no opera sin eso."
    como = {"SUBE": "sube", "BAJA": "baja", "PLANA": "está quieto"}[marea["marea"]]
    if marea.get("indicador") == "macd":
        return f"El gráfico de una hora {como} (pendiente del histograma MACD: {_coma(marea['histograma'])} centavos)."
    return f"El gráfico de una hora {como} (media de {marea['periodo']} barras en {base.pesos(marea['media'])})."


OSCILADORES = {
    "estocastico": "Estocástico lento",
    "elder_ray": "Elder-Ray",
    "williams_r": "Williams %R",
    "indice_fuerza": "Índice de Fuerza",
}


def oscilador_elegido(entrada):
    """La selección pertenece a la solicitud, no a la configuración global del dueño."""
    return (entrada.get("parametros") or {}).get("oscilador_principal")


def _senal(nombre, resultado):
    """(entrada, salida, evidencia); solo la alternativa explícitamente elegida decide la onda.
    La divergencia debe ser nueva, y no sustituye las condiciones obligatorias de Elder-Ray.
    """
    etiqueta = OSCILADORES[nombre]
    if resultado is None:
        return False, None, f"{etiqueta}: faltan datos válidos de 10 minutos."
    recientes = [d for d in resultado.get("divergencias") or [] if d["antiguedad_barras"] == 0]
    # E:29, pp. 154-155: a diferencia de la regla general del Estocástico,
    # Williams requiere que el primer extremo exceda la banda y el segundo no.
    # N1 ya calcula esta condición con la escala correcta en 'fuerte'.
    nuevas = {d["direccion"] for d in recientes
              if nombre != "williams_r" or d.get("fuerte") is True}
    alcista = "ALCISTA" in nuevas and "BAJISTA" not in nuevas
    bajista = "BAJISTA" in nuevas and "ALCISTA" not in nuevas
    if nombre == "estocastico":
        detalle = f"K lento {_coma(resultado['k'])}, D lento {_coma(resultado['d'])}"
        entra = resultado["zona"] == "SOBREVENTA" or alcista
        sale = resultado["zona"] == "SOBRECOMPRA" or bajista
    elif nombre == "elder_ray":
        detalle = f"Bear Power {_potencia(resultado['bear_power'])}, Bull Power {_potencia(resultado['bull_power'])}"
        entra = resultado["retroceso"]  # negativo y en ascenso; divergencia es confirmación, no atajo
        sale = bajista
    elif nombre == "williams_r":
        detalle = f"%R {_coma(resultado['valor'])} (0 arriba, 100 abajo)"
        entra = resultado["zona"] == "SOBREVENTA" or alcista
        sale = resultado["zona"] == "SOBRECOMPRA" or bajista
    else:  # Índice de Fuerza
        detalle = f"EMA corta {_coma(resultado['valor'])}, volumen {resultado['fuente_volumen'].lower()}"
        entra = resultado["retroceso"] and not resultado["nuevo_minimo"]
        sale = resultado["valor"] > 0 or bajista
    if nombre == "williams_r" and any(d.get("fuerte") is not True for d in recientes):
        detalle += "; divergencia sin reentrada de banda (informativa)"
    if nuevas:
        detalle += "; divergencia nueva: " + ", ".join(sorted(nuevas)).lower()
    motivo = f"{etiqueta} de 10 minutos: {detalle}."
    # Si la evidencia del mismo oscilador se contradice, no abrir un lote nuevo.
    entra = entra and not bajista and len(nuevas) < 2 and not sale
    return entra, motivo if sale else None, motivo


def es_elder(entrada):
    """Reconoce tanto el insumo interno como la solicitud pública."""
    return entrada.get("modulo") == NOMBRE or (
        ((entrada.get("estrategia") or {}).get("nivel_2") or {}).get("modulo_mecanico") == NOMBRE)


def _precio(valor):
    return type(valor) is int and valor > 0


def _referencias(entrada, nombres):
    return [{"tecnica": t["tecnica"], "marco": t["marco"]} for t in entrada.get("tecnicas") or []
            if (t["tecnica"], t["marco"]) in nombres]


def _claves_proyeccion(entrada):
    return {("marea", "60min"), (oscilador_elegido(entrada), "10min"),
            ("barra_previa", "10min"), ("canal", "10min")}


def tecnicas_proyeccion(entrada):
    """Única onda seleccionada, marea y referencias de precio; alternativas quedan en diagnóstico."""
    claves = _claves_proyeccion(entrada)
    return [t for t in entrada.get("tecnicas") or [] if (t["tecnica"], t["marco"]) in claves]


def _estado(entrada, escenario, faltan, motivo_proyeccion):
    razones = list(faltan) + list(escenario.get("faltantes_salida") or [])
    if motivo_proyeccion:
        razones.append(motivo_proyeccion)
    return {"estado": "PARCIAL" if razones else "COMPLETO",
            "motivo": " ".join(razones) if razones else None,
            "intencion": entrada["intencion"], "horizonte": entrada["horizonte"], "escenarios": [escenario]}


# Adaptación experimental de Broker: no cambia ninguna pantalla ni el canal.
# Desplazamiento fijo, no estimación estadística de probabilidad ni fuerza.
SESGO_ALCANCE = 0.20
BARRAS_CONFIRMACION = 6  # media hora de cierres de cinco minutos consecutivos


def sesgo_alcance(datos, corte, marea):
    """Solo desplaza el rango si la dirección horaria y la reciente coinciden.
    En desacuerdo, lateralidad o cobertura insuficiente, conserva la simetría.
    No modifica marea ni señal de entrada y nunca consume barras futuras.
    """
    signo = {"SUBE": 1, "BAJA": -1}.get(marea, 0)
    if not signo:
        return 0.0, "marea lateral o no disponible"
    try:
        barras = base.serie(datos, "5min", corte)[-(BARRAS_CONFIRMACION + 1):]
        tiempos = [datetime.fromisoformat(b["t"]) for b in barras]
        cierres = [b["c"] for b in barras]
    except (base.Omitida, KeyError, TypeError, ValueError):
        return 0.0, "sin cierres recientes suficientes"
    if (len(barras) != BARRAS_CONFIRMACION + 1 or not all(_precio(p) for p in cierres)
            or not timedelta(0) <= datetime.fromisoformat(corte) - tiempos[-1] < timedelta(minutes=5)
            or any(b - a != timedelta(minutes=5) for a, b in zip(tiempos, tiempos[1:]))):
        return 0.0, "sin media hora consecutiva y vigente"
    if signo * (cierres[-1] - cierres[0]) <= 0:
        return 0.0, "la media hora reciente no confirma la marea"
    return signo * SESGO_ALCANCE, "la media hora reciente confirma la marea"


def desplazar_alcance(ultimo, alcance, sesgo):
    """Extremos en centavos; el ancho logarítmico total se conserva."""
    return (max(1, round(ultimo * exp(-alcance * (1 - sesgo)))),
            max(1, round(ultimo * exp(alcance * (1 + sesgo)))))


def rango_al_cierre(datos, corte, ultimo, canal, marea, sigma):
    """Rango informativo independiente del objetivo/gatillo operativo.
    Mantiene la decisión 198: el canal se limita a lo alcanzable. La marea
    confirmada redistribuye el alcance base entre baja y suba, sin ampliar
    el ancho logarítmico total. Conserva el cálculo simétrico para calibrar.
    """
    n, _ = base.barras_restantes(corte)
    habitual = (datos or {}).get("alcance_historico")
    fuente = "histórica a esta hora"
    if not isinstance(habitual, (int, float)) or isinstance(habitual, bool) or not isfinite(habitual) or habitual < 0:
        habitual, fuente = sigma * base.FACTOR, "volatilidad (sin historia suficiente)"
    alcance = habitual * sqrt(n)
    sesgo, motivo = sesgo_alcance(datos, corte, marea)
    piso, techo = desplazar_alcance(ultimo, alcance, sesgo)
    piso_sim, techo_sim = desplazar_alcance(ultimo, alcance, 0.0)
    bajo_canal, alto_canal = min(canal["abajo"], ultimo), max(canal["arriba"], ultimo)
    return {"minimo": max(bajo_canal, piso), "maximo": min(alto_canal, techo),
            "piso_alcance": piso, "techo_alcance": techo,
            "simetrico": {"minimo": max(bajo_canal, piso_sim), "maximo": min(alto_canal, techo_sim),
                          "piso_alcance": piso_sim, "techo_alcance": techo_sim},
            "sesgo": sesgo, "motivo": motivo, "fuente": fuente}


def interpretar(entrada, *, proyectar=True):
    """Pantallas determinísticas comunes. El rango/horario mecánico es opcional e independiente.
    `activa` es la puerta de nueva compra; `onda_activa` describe solo el oscilador.
    No habilita órdenes ni altera la lógica de revisión de órdenes del N3.
    """
    ultimo, tecnicas = (entrada.get("ultimo") or {}).get("precio"), entrada.get("tecnicas") or []
    if not _precio(ultimo):
        return base._indeterminado(entrada, "No hay precio que interpretar.")
    if not tecnicas:
        return base._indeterminado(entrada, "Faltan ruedas anteriores: no hay evidencia técnica válida de Elder.")
    corte = entrada["corte"]
    n, t0 = base.barras_restantes(corte)
    if n < 1:
        return base._indeterminado(entrada, "La rueda ya terminó: no queda recorrido que proyectar.")
    marea = base._resultado(tecnicas, "marea", "60min")
    if (marea or {}).get("marea") not in SENTIDO:
        marea = None
    nombre_oscilador = oscilador_elegido(entrada)
    if nombre_oscilador not in OSCILADORES:
        return base._indeterminado(entrada, "La segunda pantalla tiene una alternativa no admitida.")
    lecturas = {nombre: base._resultado(tecnicas, nombre, "10min") for nombre in OSCILADORES}
    oscilador = lecturas[nombre_oscilador]
    onda, venta, evidencia = _senal(nombre_oscilador, oscilador)
    previa, canal = base._resultado(tecnicas, "barra_previa", "10min"), base._resultado(tecnicas, "canal", "10min")
    if not previa or not (_precio(previa.get("stop")) and _precio(previa.get("gatillo")) and previa["stop"] < previa["gatillo"]):
        previa = None
    if not canal or not (_precio(canal.get("abajo")) and _precio(canal.get("arriba")) and canal["abajo"] <= canal["arriba"]):
        canal = None
    compra = entrada["intencion"] == "COMPRA"
    # N3.revisar necesita gatillo y stop válidos incluso para una orden pendiente.
    # Sin tercera pantalla no se entrega una compra evaluable; la venta no la necesita.
    if compra and previa is None:
        return base._indeterminado(entrada, "Faltan ruedas anteriores o una barra previa válida para el gatillo y el stop de Elder.")

    sentido = (marea or {}).get("marea")
    activa = bool(compra and sentido == "SUBE" and onda and previa)
    fundamentos = [_de_la_marea(marea), evidencia]
    referencias = {("marea", "60min")} if marea else set()
    if oscilador is not None:
        referencias.add((nombre_oscilador, "10min"))
    if compra and previa:
        referencias.add(("barra_previa", "10min"))
    salida_discrecional = None
    if not compra:
        if venta:
            salida_discrecional = venta
        elif canal:
            referencias.add(("canal", "10min"))
            if ultimo >= canal["arriba"]:
                salida_discrecional = f"el precio llegó a la línea de arriba del canal ({base.pesos(canal['arriba'])})"

    faltan = []
    if not marea:
        faltan.append(fundamentos[0])
    if oscilador is None:
        faltan.append(evidencia)
    if previa is None:
        faltan.append("Falta barra previa válida.")
    faltantes_salida = []
    if not compra and not salida_discrecional:
        if canal is None:
            faltantes_salida.append("Sin canal no se puede evaluar esa alternativa de salida discrecional.")
        if oscilador is None:
            faltantes_salida.append("Sin oscilador válido no se puede evaluar su salida discrecional.")

    extras = {"marea": sentido, "oscilador_principal": nombre_oscilador,
              "onda_activa": bool(onda), "activa": activa,
              "gatillo": previa["gatillo"] if previa else None,
              "stop": previa["stop"] if previa else None,
              "tomar_ganancia": salida_discrecional,
              "estado_pantallas": "PARCIAL" if faltan else "COMPLETO",
              "faltantes_pantallas": faltan,
              "estado_salida_discrecional": "NO_APLICA" if compra else "PARCIAL" if faltantes_salida else "COMPLETO",
              "faltantes_salida": faltantes_salida,
              "origen_pantallas": "mecanico",
              "pantallas": {"marea": marea, "onda": {"tecnica": nombre_oscilador, "resultado": oscilador},
                            "alternativas": {nombre: r for nombre, r in lecturas.items() if nombre != nombre_oscilador},
                            "entrada": previa},
              "canal_referencia": canal}
    if compra:
        if sentido != "SUBE":
            extras["espera"] = fundamentos[0] + ("" if not marea else " Elder solo compra cuando sube.")
        elif not onda:
            extras["espera"] = "Falta una caída válida para comprar: " + evidencia

    recorrido = [{"hora": corte, "precio": ultimo, "tipo": "CORTE"}]
    objetivo, momento = None, None
    motivo_proyeccion = "Proyección no solicitada al motor mecánico."
    referencias_proyeccion = []
    rango = None
    incertidumbre = "No se estima un recorrido sin datos suficientes; las pantallas se evalúan por separado."
    if proyectar:
        sigma, _ = base.volatilidad(entrada.get("datos"), corte)
        if canal is None:
            motivo_proyeccion = "Sin canal válido no se estima el rango con el motor mecánico."
        elif not isinstance(sigma, (int, float)) or not isfinite(sigma) or sigma <= 0:
            motivo_proyeccion = "Sin volatilidad válida no se estima un recorrido temporal."
        else:
            # Adaptación legada: el rango y su orden se revisarán en B05-B07.
            # El gatillo y las condiciones de salida no dependen de este cálculo.
            minimo, maximo = min(canal["abajo"], ultimo), max(canal["arriba"], ultimo)

            def barras(desde, hasta, quedan):
                return base._barras_para(log(hasta / desde), sigma, max(1, quedan)) if hasta != desde else 1
            if compra:
                ida = min(barras(ultimo, minimo, n), max(1, n - 1))
                recorrido += [{"hora": base._hora(t0, ida), "precio": minimo, "tipo": "MINIMO"},
                              {"hora": base._hora(t0, min(n, ida + barras(minimo, maximo, n - ida))), "precio": maximo, "tipo": "SALIDA"}]
                fundamentos.append(f"Entre {base.pesos(canal['abajo'])} y {base.pesos(canal['arriba'])} se movió casi siempre en la última rueda: es el canal.")
            else:
                recorrido.append({"hora": base._hora(t0, barras(ultimo, maximo, n)), "precio": maximo, "tipo": "MAXIMO"})
                fundamentos.append(f"La línea de arriba del canal está en {base.pesos(canal['arriba'])}.")
            objetivo, momento = (minimo if compra else maximo), recorrido[1]["hora"]
            motivo_proyeccion = None
            referencias_proyeccion = _referencias(entrada, {("canal", "10min")})
            if (entrada.get("parametros") or {}).get("alcance_direccional") is True:
                rango = rango_al_cierre(entrada.get("datos"), corte, ultimo, canal, sentido, sigma)
                # La trayectoria legada conserva sus referencias. El rango
                # nuevo declara las suyas sin mezclarlas con señales operativas.
                rango["referencias_evidencia"] = _referencias(entrada, {("canal", "10min"), ("marea", "60min")})
            incertidumbre = ("El horario es una estimación de Broker para dibujar la proyección "
                             "(no sale de la estrategia ni interviene en la decisión). El rango de precios usa canal y alcance; el oscilador informa la onda, no modifica por sí solo esos extremos.")
    escenario = {"id": "principal", "principal": True, "direccion": SENTIDO.get(sentido, "INDETERMINADA"),
                 "recorrido_temporal": recorrido, "objetivo_precio": objetivo, "momento_objetivo": momento,
                 "incertidumbre": incertidumbre, "fundamentos": fundamentos,
                 "invalidacion": ["Si el gráfico de una hora se da vuelta, se cancela la compra o se vende (I1)."],
                 "referencias_evidencia": _referencias(entrada, referencias),
                 "referencias_proyeccion": referencias_proyeccion,
                 "referencias_informativas": _referencias(entrada, {(o, "10min") for o in OSCILADORES if o != nombre_oscilador}),
                 "estado_proyeccion": "NO_DISPONIBLE" if motivo_proyeccion else "COMPLETO",
                 "origen_proyeccion": "mecanico" if not motivo_proyeccion else None,
                 "motivo_proyeccion": motivo_proyeccion,
                 "precio_invalidacion": previa["stop"] if previa else None, **extras}
    if rango is not None:
        # Campo informativo; el recorrido legado y los campos que consume N3
        # siguen idénticos. No se le atribuye esta proyección al autor.
        escenario["rango_proyectado"] = rango
    return _estado(entrada, escenario, faltan, motivo_proyeccion)


def integrar_proyeccion_ia(entrada, pronostico, motor):
    """Añade solo el pronóstico al escenario Elder calculado por Python. La IA nunca
    decide la marea, onda, gatillo, stop, venta discrecional ni su invalidación.
    Una respuesta inválida del proveedor sigue siendo un error del corte, no un fallback.
    """
    from .contrato import validar_salida_generica
    error = validar_salida_generica(pronostico, entrada)
    if error:
        raise ValueError(error)
    canon = interpretar(entrada, proyectar=False)
    if not canon["escenarios"]:
        return {**canon, **({"ollama": pronostico["ollama"]} if "ollama" in pronostico else {})}
    plantilla = canon["escenarios"][0]
    escenarios = []
    referencia = _referencias(entrada, _claves_proyeccion(entrada))
    admisibles = pronostico["escenarios"] if pronostico["estado"] != "INDETERMINADO" else []
    n, t0 = base.barras_restantes(entrada["corte"])
    limite = datetime.fromisoformat(base._hora(t0, n))
    p0 = entrada["ultimo"]["precio"]
    principal_usable = False
    for proy in admisibles:
        if proy["objetivo_precio"] is None or len(proy["recorrido_temporal"]) < 2:
            continue
        recorrido = proy["recorrido_temporal"]
        anterior = None
        for p in recorrido:
            h = datetime.fromisoformat(p["hora"])
            precio = p.get("precio")
            if not _precio(precio) or not p0 / 2 <= precio <= p0 * 2 or h < t0 or h > limite or (anterior is not None and h <= anterior):
                raise ValueError("Pronóstico IA fuera de escala o sin orden cronológico válido para Elder.")
            anterior = h
        if datetime.fromisoformat(recorrido[0]["hora"]) != t0 or recorrido[0]["precio"] != p0 or recorrido[0].get("tipo") != "CORTE":
            raise ValueError("El pronóstico IA de Elder debe comenzar en el corte con el último precio.")
        # Derivar objetivo del propio recorrido; nunca usarlo como gatillo Elder.
        extremo = (min if entrada["intencion"] == "COMPRA" else max)(recorrido, key=lambda p: p["precio"])
        e = deepcopy(plantilla)
        e.update(id=proy["id"], principal=proy["principal"], recorrido_temporal=deepcopy(recorrido),
                 objetivo_precio=extremo["precio"], momento_objetivo=extremo["hora"],
                 direccion_proyectada=proy["direccion"], estado_proyeccion=pronostico["estado"],
                 origen_proyeccion=motor, motivo_proyeccion=pronostico.get("motivo") if pronostico["estado"] == "PARCIAL" else None,
                 incertidumbre="Pronóstico IA, no señal de las pantallas: " + proy["incertidumbre"],
                 fundamentos_proyeccion=deepcopy(proy["fundamentos"]),
                 invalidacion_proyeccion=deepcopy(proy["invalidacion"]),
                 referencias_proyeccion=referencia)
        if proy["principal"]:
            principal_usable = True
        escenarios.append(e)
    if not principal_usable:
        # No ascender una alternativa ni sustituir por un recorrido mecánico.
        plantilla["motivo_proyeccion"] = pronostico.get("motivo") or "La IA no entregó un pronóstico principal utilizable."
        plantilla["incertidumbre"] = "Sin pronóstico principal de IA; se conservan las pantallas de Elder."
        salida = _estado(entrada, plantilla, plantilla["faltantes_pantallas"], plantilla["motivo_proyeccion"])
    else:
        principal = next(e for e in escenarios if e["principal"])
        motivo = principal["motivo_proyeccion"] if principal["estado_proyeccion"] == "PARCIAL" else None
        if principal["estado_proyeccion"] == "PARCIAL" and not motivo:
            motivo = "La IA informó un pronóstico parcial."
            principal["motivo_proyeccion"] = motivo
        salida = _estado(entrada, principal, principal["faltantes_pantallas"], motivo)
        salida["escenarios"] = escenarios
    if "ollama" in pronostico:
        salida["ollama"] = pronostico["ollama"]
    return salida
