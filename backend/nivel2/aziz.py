"""Motor mecánico del nivel 2 con las estrategias de Andrew Aziz (decisión 127).

Mismo contrato que python.py (Murphy), que deriva acá cuando la estrategia declara `nivel_2.modulo_mecanico: "aziz"`.
Todo sale del capítulo 7 de «How to Day Trade for a Living», solo del lado comprador:
- E1 ABCD, E5 media móvil, E6 VWAP, E7 soporte, E8 de rojo a verde y E9 ruptura de apertura (`JUGADAS`).
- Un nivel es una ZONA, no un número. Un nivel actúa de soporte cuando el precio lo tocó y dejó de bajar.
- Meta: el próximo nivel por encima. Los que caen en la misma zona del precio no cuentan como «próximo».
- Stop: el borde de abajo de la zona del nivel que sostiene la compra (el VWAP en E9).

COMPRA. Si se cumple una estrategia, el escenario trae `jugada` y el objetivo es el precio actual: Aziz entra cuando el nivel
aguantó, no deja una orden esperando. Si ninguna se cumple, proyecta la baja hasta el soporte más cercano y la suba
posterior, sin `jugada`, y en `espera` dice qué falta. VENTA: `niveles_siguientes` son las metas, de menor a mayor.

Aziz decide con dos gráficos, el de 5 minutos y el de 1 (A:7, media móvil). Los niveles, el VWAP y las medias salen del de 5; si el precio
frenó en uno de ellos se mira en el de 1 (decisión 262) o, sin precios minuto a minuto, en el de 5.

Adaptaciones de Broker (no son del libro): si se cumplen varias a la vez se elige la de mejor beneficio/riesgo; «frenó» se
mide con los últimos `TOQUE` cierres; el horario solo sirve para dibujar."""

from math import exp, isfinite, log, sqrt

from .. import tecnica, velas
from ..simulation_inputs import APERTURA, minutos
from . import python as base

NOMBRE = "aziz"
ZONA_INICIAL = 0.4  # % del precio, si falta el parámetro
TOQUE = 3  # barras (3 minutos en el gráfico de 1; 15 en el de 5) en las que el precio tuvo que tocar el nivel
JUGADAS = {"E1": "ABCD", "E5": "media móvil", "E6": "VWAP", "E7": "soporte", "E8": "de rojo a verde",
           "E9": "ruptura de apertura"}

# decisión 282: las técnicas del nivel 1 que sostienen cada una
NIVEL_1 = {"E1": ("patron_abcd 5min",), "E5": ("medias_intradia 5min",), "E6": ("vwap 5min",), "E7": ("soporte_resistencia 5min y 1D",),
           "E8": ("vwap 5min", "cierre_anterior 1D", "confirmacion_volumen 5min"), "E9": ("rango_apertura 5min", "vwap 5min")}
PROXIMO_NIVEL = tecnica.es("Próximo nivel por encima", "soporte_resistencia 5min y 1D", "vwap 5min", "cierre_anterior 1D", "medias_moviles 1D",
                           "patron_abcd 5min")
NINGUNA = tecnica.es("Ninguna jugada cumplida", *dict.fromkeys(t for todas in NIVEL_1.values() for t in todas))


def zona(config):
    """Medio ancho de la zona de un nivel, como fracción del precio."""
    return ((config or {}).get("tecnica.soporte_resistencia_dia.tolerancia_pct") or ZONA_INICIAL) / 100


def niveles(tecnicas):
    """[(precio, descripción)] de los niveles horizontales de Aziz que pueden frenar al precio (P3: sin líneas inclinadas)."""
    out = []
    vwap = base._resultado(tecnicas, "vwap", "5min")
    if vwap:
        out.append((vwap["valor"], f"VWAP en {base.pesos(vwap['valor'])}"))
    previo = base._resultado(tecnicas, "cierre_anterior", "1D")
    if previo:
        out.append((previo["valor"], f"cierre anterior de {base.pesos(previo['valor'])}"))
    for marco, nombre in (("5min", "del día"), ("1D", "diario")):
        for n in (base._resultado(tecnicas, "soporte_resistencia", marco) or {}).get("niveles") or []:
            out.append((n["valor"], f"nivel {nombre} de {base.pesos(n['valor'])} ({n.get('toques')} toques)"))
    for m in (base._resultado(tecnicas, "medias_moviles", "1D") or {}).get("medias") or []:
        out.append((round(m["valor"]), f"media de {m.get('periodo')} días en {base.pesos(m['valor'])}"))
    b = (base._resultado(tecnicas, "patron_abcd", "5min") or {}).get("b")
    if b:
        out.append((b["valor"], f"máximo del día en {base.pesos(b['valor'])}"))
    return sorted(set(out))


def frena_en(nivel, cierres, ancho):
    """El precio tocó la zona del nivel en las últimas barras, no la perdió, dejó de bajar y sigue ahí: Aziz compra lo más
    cerca posible del nivel (decisión 133)."""
    recientes = cierres[-TOQUE:]
    piso, techo = nivel * (1 - ancho), nivel * (1 + ancho)
    return (len(recientes) == TOQUE and piso <= min(recientes) <= techo and nivel <= recientes[-1] <= techo
            and recientes[-1] >= recientes[-2])


def _jugadas(tecnicas, candidatos, cierres, ultimo, ancho, pasada_la_apertura, finos=None):
    """Estrategias que se cumplen ahora: [{id, nombre, nivel, meta, por_que}]. `meta` None = el próximo nivel. `finos`: los cierres de
    cada minuto, para saber si el precio frenó."""
    out, finos = [], finos or cierres

    def sumar(ident, nivel, por_que, meta=None):
        out.append({"id": ident, "nombre": JUGADAS[ident], "nivel": nivel, "meta": meta, "por_que": por_que})

    vwap = base._resultado(tecnicas, "vwap", "5min")
    manda_comprador = bool(vwap) and ultimo > vwap["valor"]
    abcd = base._resultado(tecnicas, "patron_abcd", "5min") or {}
    if abcd.get("estado") == "SOSTENIDO" and cierres[-1] >= cierres[-2]:
        c, b = abcd["c"]["valor"], abcd["b"]["valor"]
        if ultimo <= c * (1 + 2 * ancho):  # «cerca de C»: no se persigue el precio
            sumar("E1", c, f"El retroceso desde {base.pesos(b)} aguanta en {base.pesos(c)}.", b)
    medias = base._resultado(tecnicas, "medias_intradia", "5min")
    if medias and pasada_la_apertura and medias["tendencia"] == "ALCISTA":
        rapida = medias["medias"][0]
        if frena_en(rapida["valor"], finos, ancho):
            sumar("E5", rapida["valor"], f"Sube apoyada en la media de {rapida['periodo']} barras ({base.pesos(rapida['valor'])}).")
    if manda_comprador and frena_en(vwap["valor"], finos, ancho):
        sumar("E6", vwap["valor"], f"El VWAP ({base.pesos(vwap['valor'])}) actúa de soporte: mandan los compradores.")
    for valor, texto in candidatos:
        if valor < ultimo and texto.startswith("nivel") and frena_en(valor, finos, ancho):
            sumar("E7", valor, f"El precio frenó en un soporte: {texto}.")
    previo = base._resultado(tecnicas, "cierre_anterior", "1D")
    volumen = base._resultado(tecnicas, "confirmacion_volumen", "5min") or {}
    if previo and manda_comprador and ultimo < previo["valor"] and volumen.get("confirmacion") == "CONFIRMA_SUBA":
        sumar("E8", vwap["valor"], f"Sube con volumen hacia el cierre anterior ({base.pesos(previo['valor'])}).", previo["valor"])
    rango = base._resultado(tecnicas, "rango_apertura", "5min") or {}
    if manda_comprador and rango.get("rango_valido") and rango.get("ruptura") == "ARRIBA" and rango.get("reciente"):
        sumar("E9", vwap["valor"], f"Acaba de superar el máximo de los primeros {rango['minutos']} minutos "
                                   f"({base.pesos(rango['maximo']['valor'])}).")
    return out


def _mejor(jugadas, siguientes, ultimo, ancho):
    """Le pone meta y stop a cada estrategia y devuelve la de mejor beneficio/riesgo (None si ninguna tiene meta)."""
    completas = []
    for j in jugadas:
        meta = j["meta"] if j["meta"] and j["meta"] > ultimo else (siguientes[0][0] if siguientes else None)
        stop = round(j["nivel"] * (1 - ancho))
        if meta is None or stop >= ultimo:
            continue
        completas.append({**j, "meta": meta, "stop": stop, "ratio": round((meta - ultimo) / (ultimo - stop), 2)})
    return max(completas, key=lambda j: j["ratio"]) if completas else None


def _juego(tecnicas):
    """(está en juego, texto) según la técnica accion_en_juego; (False, por qué) si no se pudo medir."""
    juego = base._resultado(tecnicas, "accion_en_juego", "5min")
    if not juego:
        return False, "no se pudo medir si la acción está en juego"
    texto = f"abrió {juego['brecha_apertura_pct']:+.1f} % y opera {juego['volumen_relativo']:.1f} veces lo habitual"
    texto = texto.replace(".", ",")
    if "operado" in juego:  # los dos números que se comparan, para poder revisarlos (decisión 152)
        texto += " ({:,} acciones contra {:,} a esta hora)".format(juego["operado"], juego["habitual"]).replace(",", ".")
    return juego["en_juego"], texto


def _contexto(tecnicas):
    """Lo que Aziz mira además del nivel: quién manda y si la acción está en juego."""
    textos = []
    vwap = base._resultado(tecnicas, "vwap", "5min")
    if vwap:
        lado = {"ARRIBA": "arriba", "ABAJO": "abajo"}.get(vwap["posicion"], "en la línea")
        quien = {"ARRIBA": "mandan los compradores", "ABAJO": "mandan los vendedores"}.get(vwap["posicion"], "sin dominio")
        textos.append(f"Precio {lado} del VWAP ({base.pesos(vwap['valor'])}): {quien}.")
    movida, texto = _juego(tecnicas)
    textos.append(f"{'En juego' if movida else 'No está en juego'}: {texto}.")
    return textos


def _interpretar_operativo(entrada):
    ultimo = (entrada.get("ultimo") or {}).get("precio")
    tecnicas = entrada.get("tecnicas") or []
    if not isinstance(ultimo, int) or ultimo <= 0 or not tecnicas:
        return base._indeterminado(entrada, "No hay precio o técnicas válidas que interpretar.")
    corte = entrada["corte"]
    n, t0 = base.barras_restantes(corte)
    if n < 1:
        return base._indeterminado(entrada, "La rueda ya terminó: no queda recorrido que proyectar.")
    sigma, _ = base.volatilidad(entrada.get("datos"), corte)
    if sigma is None:
        return base._indeterminado(entrada, "No hay barras suficientes para medir cuánto se mueve la acción.")
    ancho = zona(entrada.get("config"))
    candidatos = niveles(tecnicas)
    siguientes = [x for x in candidatos if x[0] > ultimo * (1 + ancho)]
    debajo = [x for x in candidatos if x[0] < ultimo]
    vwap = base._resultado(tecnicas, "vwap", "5min")
    sentido = {"ARRIBA": "ALCISTA", "ABAJO": "BAJISTA", "IGUAL": "NEUTRA"}.get((vwap or {}).get("posicion"), "INDETERMINADA")
    compra = entrada["intencion"] == "COMPRA"
    fundamentos, extra, motivo = [], {}, None
    recorrido = [{"hora": corte, "precio": ultimo, "tipo": "CORTE"}]
    if compra:
        cierres = [b["c"] for b in base.serie(entrada.get("datos"), "5min", corte)]
        # los minutos sin precio no cuentan, igual que las barras sin dato
        finos = [b[0] for b in velas.finas((entrada.get("datos") or {}).get("velas"), entrada.get("barra_min"), minutos(corte) - APERTURA)]
        parametros = entrada.get("parametros") or {}
        apertura = parametros.get("minutos_apertura") or 0
        movida, medida = _juego(tecnicas)
        permitida = movida or not parametros.get("solo_acciones_en_juego")  # regla 7: solo acciones en juego (decisión 129)
        cumplidas = _jugadas(tecnicas, candidatos, cierres, ultimo, ancho, base.BARRAS_POR_RUEDA - n >= apertura / 5, finos)
        jugada = _mejor(cumplidas, siguientes, ultimo, ancho) if permitida else None
        if jugada:
            objetivo, salida, stop = ultimo, jugada["meta"], jugada["stop"]
            sentido = "ALCISTA"
            fundamentos.append(f"Se cumple la estrategia {jugada['nombre']} ({jugada['id']}). {jugada['por_que']}")
            extra["jugada"] = {k: jugada[k] for k in ("id", "nombre", "nivel", "meta", "stop", "ratio")}
        else:
            if not debajo:
                return base._indeterminado(entrada, f"No hay un nivel por debajo de {base.pesos(ultimo)}: sin soporte no se "
                                                    "inventa un precio.")
            objetivo, texto = debajo[-1]
            salida, stop = siguientes[0][0] if siguientes else None, round(objetivo * (1 - ancho))
            fundamentos.append(f"Soporte más cercano: {texto}.")
            extra["tecnica"] = (tecnica.regla("Acción en juego (regla 7)", "accion_en_juego 5min") if not permitida else
                                PROXIMO_NIVEL if cumplidas else NINGUNA)
            extra["espera"] = (f"No es una acción en juego hoy: {medida}. Aziz solo opera las que se mueven mucho ese día (regla 7)."
                               if not permitida else "Se cumple una estrategia, pero no hay un nivel por encima que marque hasta dónde puede subir."
                               if cumplidas else "No se cumple ninguna estrategia de Aziz: falta que el precio frene en un nivel, "
                                                 "que aguante un retroceso o que rompa la apertura.")
        b_obj = 1 if jugada else min(base._barras_para(log(objetivo / ultimo), sigma, n), max(1, n - 1))
        recorrido.append({"hora": base._hora(t0, b_obj), "precio": objetivo, "tipo": "MINIMO"})
        if salida is None:
            motivo = f"No hay un nivel por encima de {base.pesos(ultimo)} que marque hasta dónde puede subir (N1)."
            fundamentos.append(motivo)
        else:
            barras = b_obj + base._barras_para(log(salida / objetivo), sigma, max(1, n - b_obj))
            recorrido.append({"hora": base._hora(t0, min(n, barras)), "precio": salida, "tipo": "SALIDA"})
            texto = next((t for v, t in siguientes if v == salida), base.pesos(salida))
            fundamentos.append(f"Meta: {texto}.")
    else:
        if not siguientes:
            return base._indeterminado(entrada, f"No hay un nivel por encima de {base.pesos(ultimo)}: sin meta no se inventa un "
                                                "precio (N1).")
        objetivo, texto = siguientes[0]
        stop = round(objetivo * (1 + ancho))
        recorrido.append({"hora": base._hora(t0, base._barras_para(log(objetivo / ultimo), sigma, n)), "precio": objetivo,
                          "tipo": "MAXIMO"})
        fundamentos.append(f"Próximo nivel: {texto}.")
        extra["niveles_siguientes"] = [v for v, _ in siguientes]
    fundamentos += _contexto(tecnicas)
    escenario = {"id": "principal", "principal": True, "direccion": sentido, "recorrido_temporal": recorrido,
                 "objetivo_precio": objetivo, "momento_objetivo": recorrido[1]["hora"],
                 "incertidumbre": "El horario es una estimación de Broker para dibujar la proyección (no sale de la estrategia "
                                  "ni interviene en la decisión).",
                 "fundamentos": fundamentos,
                 "invalidacion": [(f"Si el precio {'cierra por debajo' if compra else 'supera la zona'} de {base.pesos(stop)}, hay "
                                   "que reevaluar (I1).")],
                 "referencias_evidencia": [{"tecnica": t["tecnica"], "marco": t["marco"]} for t in tecnicas],
                 "precio_invalidacion": stop, **extra}
    return {"estado": "PARCIAL" if motivo else "COMPLETO", "motivo": motivo, "intencion": entrada["intencion"],
            "horizonte": entrada["horizonte"], "escenarios": [escenario]}


def rango_informativo(entrada):
    """Alcance estadístico al cierre, separado de la jugada, su meta y su stop.
    Adaptación de Broker (decisiones 197/198), no regla de Aziz. No fija horas.
    """
    ultimo = (entrada.get("ultimo") or {}).get("precio")
    n, _ = base.barras_restantes(entrada["corte"])
    if type(ultimo) is not int or ultimo <= 0 or n < 1:
        return {"estado": "NO_DISPONIBLE", "motivo": "Sin precio válido o sin rueda restante."}
    datos = entrada.get("datos") or {}
    habitual = datos.get("alcance_historico")
    fuente = "histórica a esta hora"
    if type(habitual) not in (int, float) or not isfinite(habitual) or habitual < 0:
        sigma, _ = base.volatilidad(datos, entrada["corte"])
        if type(sigma) not in (int, float) or not isfinite(sigma) or sigma <= 0:
            return {"estado": "NO_DISPONIBLE", "motivo": "Sin historia o volatilidad suficiente."}
        habitual, fuente = sigma * base.FACTOR, "volatilidad (sin historia suficiente)"
    alcance = habitual * sqrt(n)
    try:
        piso = max(1, round(ultimo * exp(-alcance)))
        techo = round(ultimo * exp(alcance))
    except (OverflowError, ValueError):
        return {"estado": "NO_DISPONIBLE", "motivo": "Alcance estadístico no válido."}
    ancho = zona(entrada.get("config"))
    candidatos = niveles(entrada.get("tecnicas") or [])
    soporte = max((v for v, _ in candidatos if type(v) is int and 0 < v < ultimo), default=None)
    resistencia = min((v for v, _ in candidatos if type(v) is int and v > ultimo * (1 + ancho)), default=None)
    # Una referencia más próxima acota el rango; una lejana no se declara alcanzable.
    # Si no hay referencia, el extremo es exclusivamente estadístico, NUNCA una meta.
    return {"estado": "COMPLETO", "fuente": fuente, "barras_restantes": n,
            "piso_alcance": piso, "techo_alcance": techo,
            "soporte_referencia": soporte, "resistencia_referencia": resistencia,
            "minimo": max(piso, soporte) if soporte is not None else piso,
            "maximo": min(techo, resistencia) if resistencia is not None else techo}


def interpretar(entrada):
    """Conservar la salida operativa; publicar el alcance como dato independiente de su disponibilidad."""
    salida = _interpretar_operativo(entrada)
    return {**salida, "rango_informativo": rango_informativo(entrada)}
