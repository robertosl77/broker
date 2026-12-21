"""Intérprete Python del nivel 2 (decisión 120): interpreta las técnicas del nivel 1 sin consultar a una IA.

Mismo contrato que `prueba`, `ollama` y `gemini`: misma entrada, misma salida, mismo validador. Es determinístico
(la misma entrada da siempre la misma proyección) y tarda milisegundos. Sigue la estrategia vigente de Murphy:

1. Dirección (P1, P2, P3): la tendencia de mayor a menor marco (1M, 1W, 1D y 5 min), confirmada o contradicha
   por las medias móviles, el MACD, el volumen, el patrón activo y el RSI (subordinado a la tendencia). Cada
   señal suma +1 (a favor de la suba) o -1 (a favor de la baja). Con 2 o más netas a favor de un lado la dirección
   es ese lado; si no, NEUTRA.
2. Alcance de acá al cierre: la volatilidad de las barras de 5 minutos del día (o la diaria, repartida en las 72
   barras de la rueda, si todavía hay pocas barras) da cuánto puede moverse el precio en lo que queda. Se usa el
   recorrido esperado de un camino al azar: volatilidad x raíz(barras que quedan) x raíz(2/pi). Es estadística de
   los datos recibidos, no un número inventado.
3. Objetivo (PR1, PR2): COMPRA, el soporte más cercano por debajo del precio que esté al alcance (soportes del
   nivel 1, líneas de tendencia, medias móviles y el objetivo de un patrón bajista confirmado); VENTA, la
   resistencia más cercana por encima, o el objetivo de un patrón alcista confirmado. Sin ninguno al alcance, el
   extremo estadístico, y queda dicho en los fundamentos.
4. Horario: el tiempo que tarda un camino al azar en recorrer esa distancia ((distancia / volatilidad)^2 barras),
   sin pasar del cierre. Es una estimación y se informa como tal en la incertidumbre.
5. Para COMPRA el recorrido sigue después del mínimo hasta la salida prevista (la resistencia más cercana al
   alcance desde el mínimo, o el extremo estadístico): es lo que el nivel 3 usa para saber si hay con qué ganar.

Además del contrato, cada escenario trae `precio_invalidacion` (centavos): el precio que invalida el escenario.
El proponente Python del nivel 3 lo usa como stop protector (R2) para medir beneficio/riesgo (R1).
Noticias: todavía no las usa (el grafo trae texto; ver decisión 120)."""

from datetime import datetime, timedelta
from itertools import pairwise
from math import ceil, exp, log, pi, sqrt
from statistics import pstdev

from ..nivel1.contrato import Omitida, serie

NOMBRE, VERSION = "mecanico", "1"  # «mecánico» en Parámetros (titular, 21/12/2026)
CIERRE = "16:30"
BARRAS_POR_RUEDA = 72  # 10:30 a 16:30 en barras de 5 minutos
MIN_BARRAS_INTRADIA = 12  # con menos retornos de 5 minutos la volatilidad del día no es confiable
MIN_DIAS = 20
UMBRAL_DIRECCION = 2
MARCOS_MAYORES = ("1M", "1W", "1D")
FACTOR = sqrt(2 / pi)  # recorrido esperado del extremo de un camino al azar, en desvíos


def pesos(centavos):
    entero, resto = divmod(round(centavos), 100)
    return "$ " + f"{entero:,}".replace(",", ".") + f",{resto:02d}"


def _resultado(tecnicas, nombre, marco):
    t = next((t for t in tecnicas if t.get("tecnica") == nombre and t.get("marco") == marco), None)
    return (t or {}).get("resultado")


def _signo(texto, positivo, negativo):
    return 1 if texto == positivo else -1 if texto == negativo else 0


# ---------------------------------------------------------------------------------------------------------
# 1. Dirección

def direccion(tecnicas):
    """Devuelve (ALCISTA|BAJISTA|NEUTRA, puntaje, señales[(signo, texto)])."""
    senales = []
    mayor = next(((m, r) for m in MARCOS_MAYORES if (r := _resultado(tecnicas, "tendencia", m))), None)
    if mayor:
        marco, r = mayor
        senales.append((_signo(r.get("tendencia"), "ALCISTA", "BAJISTA"),
                        f"Tendencia {marco} (marco mayor): {str(r.get('tendencia')).lower()}."))
    menor = _resultado(tecnicas, "tendencia", "5min")
    if menor:
        senales.append((_signo(menor.get("tendencia"), "ALCISTA", "BAJISTA"),
                        f"Tendencia del día (5 min): {str(menor.get('tendencia')).lower()}."))
    mm = _resultado(tecnicas, "medias_moviles", "1D")
    if mm and mm.get("posicion"):
        rel = {p.get("relacion") for p in mm["posicion"]}
        s = 1 if rel == {"ARRIBA"} else -1 if rel == {"ABAJO"} else 0
        senales.append((s, "Precio " + ("arriba de" if s > 0 else "abajo de" if s < 0 else "entre")
                        + " las medias móviles " + ", ".join(str(m.get("periodo")) for m in mm.get("medias") or []) + "."))
    macd = _resultado(tecnicas, "macd", "1D")
    if macd:
        s = _signo(macd.get("posicion"), "SOBRE_SENAL", "BAJO_SENAL")
        senales.append((s, "MACD diario " + ("sobre" if s > 0 else "bajo" if s < 0 else "en") + " su señal."))
    vol = _resultado(tecnicas, "confirmacion_volumen", "5min")
    if vol:
        s = _signo(vol.get("confirmacion"), "CONFIRMA_SUBA", "CONFIRMA_BAJA")
        if s:
            senales.append((s, "El volumen del día confirma la " + ("suba." if s > 0 else "baja.")))
    for marco in ("5min", "1D"):
        pat = (_resultado(tecnicas, "patrones_precio", marco) or {}).get("activo")
        if pat and pat.get("estado") == "CONFIRMADO" and not pat.get("objetivo_alcanzado"):
            s = _signo(pat.get("direccion"), "ALCISTA", "BAJISTA")
            senales.append((s, f"Patrón {_nombre_patron(pat)} confirmado en {marco}."))
    rsi = _resultado(tecnicas, "rsi", "5min") or _resultado(tecnicas, "rsi", "1D")
    if rsi and rsi.get("zona") in ("SOBRECOMPRA", "SOBREVENTA"):  # P3: el oscilador solo advierte extremos
        s = -1 if rsi["zona"] == "SOBRECOMPRA" else 1
        senales.append((s, f"RSI en {rsi['zona'].lower()} ({rsi.get('rsi')}): advierte un posible giro."))
    puntaje = sum(s for s, _ in senales)
    d = "ALCISTA" if puntaje >= UMBRAL_DIRECCION else "BAJISTA" if puntaje <= -UMBRAL_DIRECCION else "NEUTRA"
    return d, puntaje, senales


def _nombre_patron(p):
    return {"DOBLE_TECHO": "doble techo", "DOBLE_PISO": "doble piso", "HCH": "hombro-cabeza-hombro",
            "HCH_INVERTIDO": "hombro-cabeza-hombro invertido"}.get(p.get("tipo"), str(p.get("tipo")).lower())


# ---------------------------------------------------------------------------------------------------------
# 2. Volatilidad y alcance

def volatilidad(datos, corte):
    """Desvío de los retornos logarítmicos por barra de 5 minutos y de dónde salió. None si no alcanza."""
    try:
        barras = serie(datos, "5min", corte)
    except Omitida:
        barras = []
    cierres = [b["c"] for b in barras if isinstance(b.get("c"), (int, float)) and b["c"] > 0]
    if len(cierres) > MIN_BARRAS_INTRADIA:
        r = [log(b / a) for a, b in pairwise(cierres)]
        s = pstdev(r)
        if s > 0:
            return s, f"volatilidad de las {len(r)} barras de 5 minutos de hoy"
    try:
        dias = [b["c"] for b in serie(datos, "1D", corte) if isinstance(b.get("c"), (int, float)) and b["c"] > 0]
    except Omitida:
        dias = []
    if len(dias) > MIN_DIAS:
        r = [log(b / a) for a, b in pairwise(dias)][-60:]
        s = pstdev(r) / sqrt(BARRAS_POR_RUEDA)
        if s > 0:
            return s, f"volatilidad diaria de los últimos {len(r)} días, repartida en la rueda"
    return None, None


def barras_restantes(corte):
    t = datetime.fromisoformat(corte)
    fin = t.replace(hour=int(CIERRE[:2]), minute=int(CIERRE[3:]), second=0, microsecond=0)
    return max(0, int((fin - t).total_seconds() // 300)), t


def _barras_para(distancia_log, sigma, disponibles):
    """Barras esperadas para recorrer una distancia (camino al azar), entre 1 y las disponibles."""
    return max(1, min(disponibles, ceil((abs(distancia_log) / sigma) ** 2)))


# ---------------------------------------------------------------------------------------------------------
# 3. Niveles

def niveles(tecnicas):
    """[(precio, descripción, es_patron)] de todo lo que el nivel 1 marca como piso o techo."""
    out = []
    for marco in ("5min", "1D"):
        sr = _resultado(tecnicas, "soporte_resistencia", marco)
        for n in (sr or {}).get("niveles") or []:
            out.append((n["valor"], f"nivel {marco} de {pesos(n['valor'])} ({n.get('toques')} toques)", False))
    for marco in ("5min",) + MARCOS_MAYORES:
        t = _resultado(tecnicas, "tendencia", marco)
        for clave in ("soporte", "resistencia"):
            v = ((t or {}).get(clave) or {}).get("valor")
            if isinstance(v, int):
                out.append((v, f"línea de tendencia {marco} en {pesos(v)}", False))
    mm = _resultado(tecnicas, "medias_moviles", "1D")
    for m in (mm or {}).get("medias") or []:
        if isinstance(m.get("valor"), (int, float)):
            out.append((round(m["valor"]), f"media móvil de {m.get('periodo')} días en {pesos(m['valor'])}", False))
    for marco in ("5min", "1D"):
        pat = (_resultado(tecnicas, "patrones_precio", marco) or {}).get("activo")
        if pat and pat.get("estado") == "CONFIRMADO" and not pat.get("objetivo_alcanzado"):
            v = (pat.get("objetivo") or {}).get("valor")
            if isinstance(v, int):
                out.append((v, f"objetivo del {_nombre_patron(pat)} {marco} en {pesos(v)} (altura del patrón, PR1)", True))
    return out


def _mas_cercano(candidatos, precio, limite, abajo):
    """El nivel más cercano al precio, del lado pedido, que no pase el límite de alcance."""
    if abajo:
        validos = [c for c in candidatos if limite <= c[0] < precio]
        return max(validos, key=lambda c: c[0]) if validos else None
    validos = [c for c in candidatos if precio < c[0] <= limite]
    return min(validos, key=lambda c: c[0]) if validos else None


# ---------------------------------------------------------------------------------------------------------
# Intérprete

def _indeterminado(entrada, motivo):
    return {"estado": "INDETERMINADO", "motivo": motivo, "intencion": entrada["intencion"],
            "horizonte": entrada["horizonte"], "escenarios": []}


def _hora(t, barras):
    return (t + timedelta(minutes=5 * barras)).isoformat()


def interpretar(entrada):
    """entrada: {intencion, horizonte, corte, instrumento, ultimo, tecnicas, datos, config, ...}"""
    ultimo = (entrada.get("ultimo") or {}).get("precio")
    tecnicas = entrada.get("tecnicas") or []
    if not isinstance(ultimo, int) or ultimo <= 0 or not tecnicas:
        return _indeterminado(entrada, "No hay precio o técnicas válidas que interpretar.")
    corte = entrada["corte"]
    n, t0 = barras_restantes(corte)
    if n < 1:
        return _indeterminado(entrada, "La rueda ya terminó: no queda recorrido que proyectar.")
    sigma, fuente_sigma = volatilidad(entrada.get("datos"), corte)
    if sigma is None:
        return _indeterminado(entrada, "No hay barras suficientes para medir cuánto se mueve la acción.")
    tolerancia = ((entrada.get("config") or {}).get("tecnica.soporte_resistencia.tolerancia_pct") or 0) / 100
    sentido, puntaje, senales = direccion(tecnicas)
    alcance = sigma * sqrt(n) * FACTOR
    piso, techo = round(ultimo * exp(-alcance)), round(ultimo * exp(alcance))
    candidatos = niveles(tecnicas)
    compra = entrada["intencion"] == "COMPRA"
    elegido = _mas_cercano(candidatos, ultimo, piso if compra else techo, abajo=compra)
    if elegido:
        objetivo, origen = elegido[0], elegido[1]
        stop = round(objetivo * (1 - tolerancia)) if compra else round(objetivo * (1 + tolerancia))
    else:
        objetivo = piso if compra else techo
        origen = ("sin soporte al alcance: mínimo probable por volatilidad" if compra
                  else "sin resistencia al alcance: máximo probable por volatilidad")
        # sin nivel que lo sostenga, el escenario se invalida si el precio recorre el doble de lo esperado
        stop = round(ultimo * exp(-2 * alcance)) if compra else round(ultimo * exp(2 * alcance))
    b_obj = _barras_para(log(objetivo / ultimo), sigma, n)
    recorrido = [{"hora": corte, "precio": ultimo, "tipo": "CORTE"},
                 {"hora": _hora(t0, b_obj), "precio": objetivo, "tipo": "MINIMO" if compra else "MAXIMO"}]
    fundamentos = [f"{'Mínimo' if compra else 'Máximo'} previsto {pesos(objetivo)}: {origen}."]
    if compra:
        resto = n - b_obj
        if resto >= 1:
            techo_salida = round(objetivo * exp(sigma * sqrt(resto) * FACTOR))
            sube = _mas_cercano(candidatos, round(objetivo * (1 + tolerancia)), techo_salida, abajo=False)
            salida = sube[0] if sube else techo_salida
            recorrido.append({"hora": _hora(t0, b_obj + _barras_para(log(salida / objetivo), sigma, resto)),
                              "precio": salida, "tipo": "SALIDA"})
            fundamentos.append(f"Después del mínimo, rebote probable hasta {pesos(salida)}: "
                               + (sube[1] if sube else "sin resistencia al alcance, máximo probable por volatilidad") + ".")
    fundamentos += [texto for _, texto in senales][:5]
    fundamentos.append(f"Dirección {sentido.lower()}: {puntaje:+d} señales netas (hacen falta {UMBRAL_DIRECCION}).")
    rango = f"{pesos(piso)} a {pesos(techo)}"
    incertidumbre = (f"Rango probable de acá al cierre: {rango} ({fuente_sigma}). El horario es el tiempo típico "
                     f"para recorrer esa distancia, no una certeza.")
    invalidacion = [(f"Si el precio {'cae por debajo' if compra else 'sube por encima'} de {pesos(stop)}, "
                     f"el {'piso' if compra else 'techo'} no se sostiene y hay que reevaluar (I1).")]
    completo = not compra or len(recorrido) == 3
    escenario = {"id": "principal", "principal": True, "direccion": sentido, "recorrido_temporal": recorrido,
                 "objetivo_precio": objetivo, "momento_objetivo": recorrido[1]["hora"],
                 "incertidumbre": incertidumbre, "fundamentos": fundamentos, "invalidacion": invalidacion,
                 "referencias_evidencia": [{"tecnica": t["tecnica"], "marco": t["marco"]} for t in tecnicas],
                 "precio_invalidacion": stop}
    return {"estado": "COMPLETO" if completo else "PARCIAL",
            "motivo": None if completo else "No queda rueda después del mínimo para prever una salida.",
            "intencion": entrada["intencion"], "horizonte": entrada["horizonte"], "escenarios": [escenario]}
