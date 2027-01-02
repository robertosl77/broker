"""Intérprete Python del nivel 2 (decisión 120): interpreta las técnicas del nivel 1 sin consultar a una IA.

Mismo contrato que `ollama` y `gemini`: misma entrada, misma salida, mismo validador. Es determinístico
(la misma entrada da siempre la misma proyección) y tarda milisegundos.

Por defecto aplica SOLO reglas de la estrategia de Murphy (decisión 124):
1. Dirección (P1): la tendencia del marco mayor disponible (1M, 1W o 1D). Si esa tendencia está rota, o el RSI
   diario diverge en contra, deja de ser alcista y se espera (`_aviso`, decisión 134). Las demás técnicas confirman o
   contradicen (P2, P3): se informan en los fundamentos, no votan.
2. Objetivo (PR1, PR2): COMPRA, el soporte más cercano por debajo del precio (niveles, líneas de tendencia, medias
   móviles, objetivo de un patrón bajista confirmado); VENTA, la resistencia más cercana por encima, o el objetivo
   de un patrón alcista confirmado. Sin ninguno: INDETERMINADO, no se inventa un precio (PR3).
3. Para COMPRA la salida prevista es la resistencia más cercana por encima del precio. Sin ella no hay salida.
4. Stop (R2): debajo del soporte, a la tolerancia de soportes y resistencias (1 %). Murphy propone el filtro de 1 %
   para operaciones cortas (cap. 4) y poner el stop debajo del soporte más cercano (cap. 16).

Agregados que NO son de Murphy: solo se usan si la estrategia los declara en `configuracion.parametros` (los declara
«Roberto IA»):
- `objetivo_por_volatilidad`: limita los niveles a lo que el precio suele recorrer de acá al cierre (volatilidad x
  raíz(barras que quedan) x raíz(2/pi)) y, si no hay ninguno al alcance, usa ese extremo como objetivo o salida.
- `senales_netas_minimas`: la dirección sale de sumar las señales de todas las técnicas (+1 / -1).

El horario tampoco es de Murphy: es una estimación de Broker (lo que tarda un camino al azar en recorrer esa
distancia) para poder dibujar la proyección. No interviene en ninguna decisión y se aclara en la incertidumbre.

Además del contrato, cada escenario trae `precio_invalidacion` (centavos): el precio que invalida el escenario.
El proponente Python del nivel 3 lo usa como stop protector (R2) para medir beneficio/riesgo (R1).
Noticias: todavía no las usa (el grafo trae texto; ver decisión 120)."""

import re
from datetime import datetime, timedelta
from functools import lru_cache
from itertools import pairwise
from math import ceil, exp, log, pi, sqrt
from statistics import pstdev

from .. import tecnica
from ..nivel1.contrato import Omitida, serie
from ..simulation_inputs import BARRAS_POR_RUEDA, CIERRE_DEL_DIA

NOMBRE, VERSION = "mecanico", "2"  # «mecánico» en Parámetros (titular, 21/12/2026)
MIN_BARRAS_INTRADIA = 12  # con menos retornos de 5 minutos la volatilidad del día no es confiable
MIN_DIAS = 20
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

def direccion(tecnicas, senales_netas=None):
    """Devuelve (dirección, puntaje, señales[(signo, texto)]).

    Murphy: manda la tendencia del marco mayor (lateral = NEUTRA; sin tendencia medible = INDETERMINADA). Con
    `senales_netas` (agregado, no es de Murphy) manda la suma de todas las señales si llega a ese número."""
    senales = []
    mayor = next(((m, r) for m in MARCOS_MAYORES if (r := _resultado(tecnicas, "tendencia", m))), None)
    if mayor:
        marco, r = mayor
        senales.append((_de_tendencia(r), f"Tendencia {marco} (marco mayor): {_texto_tendencia(r)}."))
    menor = _resultado(tecnicas, "tendencia", "5min")
    if menor:
        senales.append((_de_tendencia(menor), f"Tendencia del día (5 min): {_texto_tendencia(menor)}."))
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
        if pat and pat.get("apto") and not pat.get("objetivo_alcanzado"):  # decisión 164
            s = _signo(pat.get("direccion"), "ALCISTA", "BAJISTA")
            senales.append((s, f"Patrón {_nombre_patron(pat)} confirmado en {marco}."))
    rsi = _resultado(tecnicas, "rsi", "5min") or _resultado(tecnicas, "rsi", "1D")
    if rsi and rsi.get("zona") in ("SOBRECOMPRA", "SOBREVENTA"):  # P3: el oscilador solo advierte extremos
        s = -1 if rsi["zona"] == "SOBRECOMPRA" else 1
        senales.append((s, f"RSI en {rsi['zona'].lower()} ({rsi.get('rsi')}): advierte un posible giro."))
    diario = _resultado(tecnicas, "rsi", "1D") or {}
    if diario.get("divergencia"):
        senales.append((_signo(diario["divergencia"], "ALCISTA", "BAJISTA"),
                        f"Divergencia {diario['divergencia'].lower()} del RSI diario: el precio y el índice no se confirman."))
    puntaje = sum(s for s, _ in senales)
    if senales_netas:
        d = "ALCISTA" if puntaje >= senales_netas else "BAJISTA" if puntaje <= -senales_netas else "NEUTRA"
    elif mayor:
        d = {1: "ALCISTA", -1: "BAJISTA"}.get(_de_tendencia(mayor[1]), "NEUTRA")
        if d == "ALCISTA" and diario.get("divergencia") == "BAJISTA":
            d = "NEUTRA"
    else:
        d = "INDETERMINADA"
    return d, puntaje, senales


def _de_tendencia(r):
    """+1 alcista, -1 bajista; 0 si es lateral o si la tendencia ya se rompió."""
    return 0 if r.get("rota") else _signo(r.get("tendencia"), "ALCISTA", "BAJISTA")


def _texto_tendencia(r):
    return str(r.get("tendencia")).lower() + (", pero está rota" if r.get("rota") else "")


def _aviso(tecnicas):
    """Por qué una tendencia que venía alcista ya no alcanza para comprar, o None."""
    mayor = next((r for m in MARCOS_MAYORES if (r := _resultado(tecnicas, "tendencia", m))), None)
    if not mayor or mayor.get("tendencia") != "ALCISTA":
        return None
    if mayor.get("rota"):
        return "La tendencia venía alcista, pero el precio la rompió: Murphy lo toma como aviso de cambio."
    if (_resultado(tecnicas, "rsi", "1D") or {}).get("divergencia") == "BAJISTA":
        return "El precio hizo un máximo más alto y el RSI diario no lo acompañó: Murphy lo toma como aviso de giro."
    return None


def _nombre_patron(p):
    return {"DOBLE_TECHO": "doble techo", "DOBLE_PISO": "doble piso", "HCH": "hombro-cabeza-hombro",
            "HCH_INVERTIDO": "hombro-cabeza-hombro invertido"}.get(p.get("tipo"), str(p.get("tipo")).lower())


# ---------------------------------------------------------------------------------------------------------
# 2. Volatilidad y alcance

@lru_cache(maxsize=512)
def _desvio(cierres, ultimos=None):
    """(desvío de los retornos logarítmicos, cuántos). En un corte se pide varias veces con los mismos precios (decisión 310)."""
    r = [log(b / a) for a, b in pairwise(cierres)]
    r = r[-ultimos:] if ultimos else r
    return pstdev(r), len(r)


def volatilidad(datos, corte):
    """Desvío de los retornos logarítmicos por barra de 5 minutos y de dónde salió. None si no alcanza."""
    try:
        barras = serie(datos, "5min", corte)
    except Omitida:
        barras = []
    cierres = [b["c"] for b in barras if isinstance(b.get("c"), (int, float)) and b["c"] > 0]
    if len(cierres) > MIN_BARRAS_INTRADIA:
        s, n = _desvio(tuple(cierres))
        if s > 0:
            return s, f"volatilidad de las {n} barras de 5 minutos de hoy"
    try:
        dias = [b["c"] for b in serie(datos, "1D", corte) if isinstance(b.get("c"), (int, float)) and b["c"] > 0]
    except Omitida:
        dias = []
    if len(dias) > MIN_DIAS:
        s, n = _desvio(tuple(dias), 60)
        s /= sqrt(BARRAS_POR_RUEDA)
        if s > 0:
            return s, f"volatilidad diaria de los últimos {n} días, repartida en la rueda"
    return None, None


def barras_restantes(corte):
    t = datetime.fromisoformat(corte)
    cierre = CIERRE_DEL_DIA.get()
    fin = t.replace(hour=cierre // 60, minute=cierre % 60, second=0, microsecond=0)
    return max(0, int((fin - t).total_seconds() // 300)), t


def _barras_para(distancia_log, sigma, disponibles):
    """Barras esperadas para recorrer una distancia (camino al azar), entre 1 y las disponibles."""
    return max(1, min(disponibles, ceil((abs(distancia_log) / sigma) ** 2)))


def al_alcance(estrategia, datos, corte, ultimo, habitual=None):
    """(piso, techo) de lo que el precio suele recorrer desde el corte hasta el cierre, para limitar el mínimo y el máximo que se
    muestran (decisiones 183 y 197). None si no corresponde: rige con las reglas de este módulo y con Elder; los demás autores con módulo
    propio traen las suyas, y con `objetivo_por_volatilidad` los niveles ya vienen limitados. `habitual`: lo que se alejó el
    precio desde esta hora hasta el cierre en las últimas ruedas (`velas.alcance`, decisión 198). No interviene en ninguna decisión."""
    parametros = (estrategia.get("configuracion") or {}).get("parametros") or {}
    if (estrategia.get("nivel_2") or {}).get("modulo_mecanico") not in (None, "elder") or parametros.get("objetivo_por_volatilidad"):
        return None
    n, _ = barras_restantes(corte)
    if n < 1:
        return None
    if habitual is None:  # sin ruedas anteriores que mirar a esta hora: precios inventados, o los primeros minutos del día
        sigma, _ = volatilidad(datos, corte)
        if sigma is None:
            return None
        habitual = sigma * FACTOR
    alcance = habitual * sqrt(n)
    return round(ultimo * exp(-alcance)), round(ultimo * exp(alcance))


# ---------------------------------------------------------------------------------------------------------
# 3. Niveles

def niveles(tecnicas):
    """[(precio, descripción, es_patron, papel)] de todo lo que el nivel 1 marca como piso o techo. Papel: None si no lo informa."""
    out = []
    for marco in ("5min", "1D"):
        sr = _resultado(tecnicas, "soporte_resistencia", marco)
        for n in (sr or {}).get("niveles") or []:
            out.append((n["valor"], f"nivel {marco} de {pesos(n['valor'])} ({n.get('toques')} toques)", False, n.get("rol")))
    for marco in ("5min",) + MARCOS_MAYORES:
        t = _resultado(tecnicas, "tendencia", marco)
        for clave in ("soporte", "resistencia"):
            punto = (t or {}).get(clave) or {}
            v = punto.get("valor")
            if isinstance(v, int):
                out.append((v, f"línea de tendencia {marco} en {pesos(v)}", False, punto.get("rol")))
    mm = _resultado(tecnicas, "medias_moviles", "1D")
    for m in (mm or {}).get("medias") or []:
        if isinstance(m.get("valor"), (int, float)):
            out.append((round(m["valor"]), f"media móvil de {m.get('periodo')} días en {pesos(m['valor'])}", False, None))
    for marco in ("5min", "1D"):
        pat = (_resultado(tecnicas, "patrones_precio", marco) or {}).get("activo")
        if pat and pat.get("apto") and not pat.get("objetivo_alcanzado"):  # decisión 164
            v = (pat.get("objetivo") or {}).get("valor")
            if isinstance(v, int):
                out.append((v, f"objetivo del {_nombre_patron(pat)} {marco} en {pesos(v)} (altura del patrón, PR1)", True, None))
    return out


def _tecnica_del_nivel(origen, compra):
    """Qué técnica puso el precio previsto, sin el número (decisión 282): «Soporte 1D», «Línea de tendencia 1W»."""
    nombre = re.split(r" (?:de|en) \$", origen)[0]
    if nombre.startswith("nivel "):
        return tecnica.es(("Soporte " if compra else "Resistencia ") + nombre[6:], f"soporte_resistencia {nombre[6:]}")
    if nombre.startswith("sin "):
        return tecnica.es("Volatilidad")
    marco = nombre.rsplit(" ", 1)[1]
    usa = f"tendencia {marco}" if nombre.startswith("línea") else "medias_moviles 1D" if nombre.startswith("media") else f"patrones_precio {marco}"
    return tecnica.es(nombre[0].upper() + nombre[1:], usa)


def _tecnica_de_la_tendencia(tecnicas):
    """La del marco mayor, que en Murphy habilita la compra, con el RSI si fue el que avisó del giro."""
    mayor = next(((m, r) for m in MARCOS_MAYORES if (r := _resultado(tecnicas, "tendencia", m))), None)
    rsi = _aviso(tecnicas) and not mayor[1].get("rota")
    return tecnica.es("Tendencia del marco mayor", *([f"tendencia {mayor[0]}"] if mayor else ["tendencia 1M, 1W y 1D"]), *(["rsi 1D"] if rsi else []))


def techo_a_prueba(candidatos, precio, tolerancia):
    """El techo que el precio acaba de pasar sin superarlo con claridad (decisión 242), o None. Mientras no lo supere, la resistencia
    que sigue más arriba no es un objetivo defendible."""
    validos = [c for c in candidatos if c[3] == "RESISTENCIA" and precio / (1 + tolerancia) <= c[0] <= precio]
    return max(validos, key=lambda c: c[0]) if validos else None


def _mas_cercano(candidatos, precio, limite, abajo):
    """El nivel más cercano al precio, del lado pedido, que no pase el límite de alcance (None = sin límite)."""
    if limite is None:
        limite = 0 if abajo else float("inf")
    if abajo:
        validos = [c for c in candidatos if limite <= c[0] < precio and c[3] != "RESISTENCIA"]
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
    """entrada: {intencion, horizonte, corte, instrumento, ultimo, tecnicas, datos, config, parametros, modulo, ...}

    `modulo` es `nivel_2.modulo_mecanico` de la estrategia: un autor con otra forma de operar trae sus propias reglas
    (decisión 127). Sin él rigen las de acá."""
    if entrada.get("modulo"):
        from . import aziz, connors, elder, murphy_plazo
        autor = {"aziz": aziz, "connors": connors, "elder": elder, "murphy_plazo": murphy_plazo}.get(entrada["modulo"])
        if autor is None:
            raise ValueError(f"El motor mecánico no conoce las reglas «{entrada['modulo']}».")
        return autor.interpretar(entrada)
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
    parametros = entrada.get("parametros") or {}
    por_volatilidad = bool(parametros.get("objetivo_por_volatilidad"))
    senales_netas = parametros.get("senales_netas_minimas")
    tolerancia = ((entrada.get("config") or {}).get("tecnica.soporte_resistencia.tolerancia_pct") or 0) / 100
    sentido, puntaje, senales = direccion(tecnicas, senales_netas)
    alcance = sigma * sqrt(n) * FACTOR
    piso, techo = round(ultimo * exp(-alcance)), round(ultimo * exp(alcance))
    candidatos = niveles(tecnicas)
    compra = entrada["intencion"] == "COMPRA"
    limite = (piso if compra else techo) if por_volatilidad else None
    elegido = _mas_cercano(candidatos, ultimo, limite, abajo=compra)
    if elegido:
        objetivo, origen = elegido[0], elegido[1]
        stop = round(objetivo * (1 - tolerancia)) if compra else round(objetivo * (1 + tolerancia))
    elif por_volatilidad:
        objetivo = piso if compra else techo
        origen = ("sin soporte al alcance: mínimo probable por volatilidad" if compra
                  else "sin resistencia al alcance: máximo probable por volatilidad")
        # sin nivel que lo sostenga, el escenario se invalida si el precio recorre el doble de lo esperado
        stop = round(ultimo * exp(-2 * alcance)) if compra else round(ultimo * exp(2 * alcance))
    else:
        return _indeterminado(entrada, f"No hay {'un soporte por debajo' if compra else 'una resistencia por encima'} "
                                       f"de {pesos(ultimo)}: sin objetivo defendible no se inventa un precio (PR3).")
    b_obj = _barras_para(log(objetivo / ultimo), sigma, n)
    if compra and not por_volatilidad:
        b_obj = min(b_obj, max(1, n - 1))  # el horario es solo para dibujar: no puede dejar afuera la salida
    recorrido = [{"hora": corte, "precio": ultimo, "tipo": "CORTE"},
                 {"hora": _hora(t0, b_obj), "precio": objetivo, "tipo": "MINIMO" if compra else "MAXIMO"}]
    fundamentos = [f"{'Mínimo' if compra else 'Máximo'} previsto {pesos(objetivo)}: {origen}."]
    sin_salida = None
    if compra:
        resto = n - b_obj
        salida, de_donde = _salida(candidatos, ultimo, objetivo, sigma, resto, tolerancia, por_volatilidad)
        if salida is not None and (techo_cerca := techo_a_prueba(candidatos, ultimo, tolerancia)):
            salida, de_donde = None, (f"El precio está probando un techo que todavía no superó con claridad (más de {100 * tolerancia:g} %): "
                                      f"{techo_cerca[1]}. Hasta entonces no hay hasta dónde prever la suba (Murphy, cap. 4).")
        if salida is None:
            sin_salida = de_donde
            fundamentos.append(de_donde)
        else:
            barras = b_obj + _barras_para(log(salida / objetivo), sigma, max(1, resto))
            recorrido.append({"hora": _hora(t0, min(n, barras)), "precio": salida, "tipo": "SALIDA"})
            fundamentos.append(f"Después del mínimo, {'rebote probable' if por_volatilidad else 'suba prevista'} "
                               f"hasta {pesos(salida)}: {de_donde}.")
    fundamentos += [texto for _, texto in senales][:5]
    if senales_netas:
        fundamentos.append(f"Dirección {sentido.lower()}: {puntaje:+d} señales netas (hacen falta {senales_netas}).")
    else:
        fundamentos.append(f"Dirección {sentido.lower()}: la marca la tendencia del marco mayor.")
    horario = ("El horario es una estimación de Broker para dibujar la proyección (no sale de la estrategia ni "
               "interviene en la decisión).")
    incertidumbre = (f"Rango probable de acá al cierre: {pesos(piso)} a {pesos(techo)} ({fuente_sigma}). El horario es el "
                     "tiempo típico para recorrer esa distancia, no una certeza." if por_volatilidad else horario)
    invalidacion = [(f"Si el precio {'cae por debajo' if compra else 'sube por encima'} de {pesos(stop)}, "
                     f"el {'piso' if compra else 'techo'} no se sostiene y hay que reevaluar (I1).")]
    escenario = {"id": "principal", "principal": True, "direccion": sentido, "recorrido_temporal": recorrido,
                 "objetivo_precio": objetivo, "momento_objetivo": recorrido[1]["hora"],
                 "incertidumbre": incertidumbre, "fundamentos": fundamentos, "invalidacion": invalidacion,
                 "referencias_evidencia": [{"tecnica": t["tecnica"], "marco": t["marco"]} for t in tecnicas],
                 "precio_invalidacion": stop, "tecnica": _tecnica_del_nivel(origen, compra),
                 "tecnica_tendencia": _tecnica_de_la_tendencia(tecnicas), "tecnica_salida": None if sin_salida or not compra else _tecnica_del_nivel(de_donde, False), **({"aviso": aviso} if (aviso := _aviso(tecnicas)) else {})}
    return {"estado": "PARCIAL" if sin_salida else "COMPLETO", "motivo": sin_salida,
            "intencion": entrada["intencion"], "horizonte": entrada["horizonte"], "escenarios": [escenario]}


def _salida(candidatos, ultimo, objetivo, sigma, resto, tolerancia, por_volatilidad):
    """(precio, de dónde sale) de la salida prevista de una compra, o (None, por qué no hay)."""
    if not por_volatilidad:
        sube = _mas_cercano(candidatos, ultimo, None, abajo=False)
        falta = f"No hay una resistencia por encima de {pesos(ultimo)} que marque hasta dónde puede subir (PR3)."
        return (sube[0], sube[1]) if sube else (None, falta)
    if resto < 1:
        return None, "No queda rueda después del mínimo para prever una salida."
    techo = round(objetivo * exp(sigma * sqrt(resto) * FACTOR))
    sube = _mas_cercano(candidatos, round(objetivo * (1 + tolerancia)), techo, abajo=False)
    return (sube[0], sube[1]) if sube else (techo, "sin resistencia al alcance, máximo probable por volatilidad")
