"""Triple pantalla de Elder (E:43), adaptada a marcos de 60 y 10 minutos.
La marea seleccionada filtra la compra, un único oscilador elegido identifica
el retroceso y la tercera pantalla fija el gatillo. Las alternativas no son
votos ni sustituyen a la marea. El canal conserva su papel técnico/proyectivo.
El Nivel 3 sigue recibiendo marea/gatillo/stop/activa/tomar_ganancia sin cambios.
"""

from math import log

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
    return (entrada.get("config") or {}).get("elder.oscilador") or (entrada.get("parametros") or {}).get("oscilador_principal", "estocastico")


def _senal(nombre, resultado):
    """(entrada, salida, evidencia); solo la alternativa explícitamente elegida decide la onda.
    La divergencia debe ser nueva, y no sustituye las condiciones obligatorias de Elder-Ray.
    """
    etiqueta = OSCILADORES[nombre]
    if resultado is None:
        return False, None, f"{etiqueta}: faltan datos válidos de 10 minutos."
    nuevas = {d["direccion"] for d in resultado.get("divergencias") or [] if d["antiguedad_barras"] == 0}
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
    if nuevas:
        detalle += "; divergencia nueva: " + ", ".join(sorted(nuevas)).lower()
    motivo = f"{etiqueta} de 10 minutos: {detalle}."
    # Si la evidencia del mismo oscilador se contradice, no abrir un lote nuevo.
    entra = entra and not bajista and len(nuevas) < 2 and not sale
    return entra, motivo if sale else None, motivo


def interpretar(entrada):
    ultimo, tecnicas = (entrada.get("ultimo") or {}).get("precio"), entrada.get("tecnicas") or []
    if not isinstance(ultimo, int) or ultimo <= 0:
        return base._indeterminado(entrada, "No hay precio que interpretar.")
    corte = entrada["corte"]
    n, t0 = base.barras_restantes(corte)
    if n < 1:
        return base._indeterminado(entrada, "La rueda ya terminó: no queda recorrido que proyectar.")
    marea = base._resultado(tecnicas, "marea", "60min")
    nombre_oscilador = oscilador_elegido(entrada)
    if nombre_oscilador not in OSCILADORES:
        return base._indeterminado(entrada, "La segunda pantalla tiene una alternativa no admitida.")
    lecturas = {nombre: base._resultado(tecnicas, nombre, "10min") for nombre in OSCILADORES}
    oscilador = lecturas[nombre_oscilador]
    activa, venta, evidencia = _senal(nombre_oscilador, oscilador)
    previa, canal = base._resultado(tecnicas, "barra_previa", "10min"), base._resultado(tecnicas, "canal", "10min")
    if not previa or not canal:
        return base._indeterminado(entrada, "Faltan ruedas anteriores guardadas: Elder necesita más de un día de barras de 10 minutos.")
    sigma, _ = base.volatilidad(entrada.get("datos"), corte)
    if sigma is None:
        return base._indeterminado(entrada, "No hay barras suficientes para medir cuánto se mueve la acción.")
    compra = entrada["intencion"] == "COMPRA"
    minimo, maximo = min(canal["abajo"], ultimo), max(canal["arriba"], ultimo)
    fundamentos = [_de_la_marea(marea)]
    extra = {"marea": (marea or {}).get("marea"), "oscilador_principal": nombre_oscilador,
             "pantallas": {"marea": marea, "onda": {"tecnica": nombre_oscilador, "resultado": oscilador},
                           "alternativas": {nombre: r for nombre, r in lecturas.items() if nombre != nombre_oscilador},
                           "entrada": previa}}
    fundamentos.append(evidencia)
    recorrido = [{"hora": corte, "precio": ultimo, "tipo": "CORTE"}]

    def barras(desde, hasta, quedan):
        return base._barras_para(log(hasta / desde), sigma, max(1, quedan)) if hasta != desde else 1
    if compra:
        extra |= {"gatillo": previa["gatillo"], "stop": previa["stop"], "activa": activa}
        if extra["marea"] != "SUBE":
            extra["espera"] = fundamentos[0] + ("" if not marea else " Elder solo compra cuando sube.")
        elif not activa:
            extra["espera"] = "Falta una caída válida para comprar: " + evidencia
        ida = min(barras(ultimo, minimo, n), max(1, n - 1))
        recorrido += [{"hora": base._hora(t0, ida), "precio": minimo, "tipo": "MINIMO"},
                      {"hora": base._hora(t0, min(n, ida + barras(minimo, maximo, n - ida))), "precio": maximo, "tipo": "SALIDA"}]
        fundamentos.append(f"Entre {base.pesos(canal['abajo'])} y {base.pesos(canal['arriba'])} se movió casi siempre en la última rueda: es el canal.")
    else:
        recorrido.append({"hora": base._hora(t0, barras(ultimo, maximo, n)), "precio": maximo, "tipo": "MAXIMO"})
        if venta:
            extra["tomar_ganancia"] = venta
        elif ultimo >= canal["arriba"]:
            extra["tomar_ganancia"] = f"el precio llegó a la línea de arriba del canal ({base.pesos(canal['arriba'])})"
        fundamentos.append(f"La línea de arriba del canal está en {base.pesos(canal['arriba'])}.")
    escenario = {"id": "principal", "principal": True, "direccion": SENTIDO.get(extra["marea"], "INDETERMINADA"), "recorrido_temporal": recorrido,
                 "objetivo_precio": minimo if compra else maximo, "momento_objetivo": recorrido[1]["hora"],
                 "incertidumbre": "El horario es una estimación de Broker para dibujar la proyección (no sale de la estrategia "
                                  "ni interviene en la decisión).",
                 "fundamentos": fundamentos, "invalidacion": ["Si el gráfico de una hora se da vuelta, se cancela la compra o se vende (I1)."],
                 "referencias_evidencia": [{"tecnica": t["tecnica"], "marco": t["marco"]} for t in tecnicas],
                 "precio_invalidacion": previa["stop"], **extra}
    faltan = not marea or oscilador is None
    return {"estado": "PARCIAL" if faltan else "COMPLETO", "motivo": (escenario.get("espera") or evidencia) if faltan else None,
            "intencion": entrada["intencion"], "horizonte": entrada["horizonte"], "escenarios": [escenario]}
