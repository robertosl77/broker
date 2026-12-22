"""Intérpretes del nivel 2. Reciben los resultados válidos del nivel 1 y devuelven la proyección.

`prueba` reemplaza a Ollama mientras no esté conectado (decisión 59): mismo formato de entrada y salida.
Es determinístico y NO estima objetivos ni horarios: solo traduce lo que dicen las medias móviles.
"""

NOMBRE_PRUEBA, VERSION_PRUEBA = "prueba", "1"


def prueba(entrada):
    """entrada: {intencion, horizonte, corte, instrumento, ultimo, tecnicas: [resultados válidos]}"""
    medias = next((t for t in entrada["tecnicas"] if t["tecnica"] == "medias_moviles"), None)
    ultimo = entrada["ultimo"]["precio"] if entrada.get("ultimo") else None
    if medias is None or ultimo is None:
        return {"estado": "INDETERMINADO", "motivo": "No hay resultados válidos que interpretar.",
                "intencion": entrada["intencion"], "horizonte": entrada["horizonte"], "escenarios": []}
    relaciones = [p["relacion"] for p in medias["resultado"]["posicion"]]
    direccion = ("ALCISTA" if all(r == "ARRIBA" for r in relaciones)
                 else "BAJISTA" if all(r == "ABAJO" for r in relaciones) else "NEUTRA")
    periodos = ", ".join(str(m["periodo"]) for m in medias["resultado"]["medias"])
    return {
        "estado": "PARCIAL",
        "motivo": "Intérprete de prueba: no estima objetivo de precio ni momento.",
        "intencion": entrada["intencion"],
        "horizonte": entrada["horizonte"],
        "escenarios": [{
            "id": "principal", "principal": True, "direccion": direccion,
            "recorrido_temporal": [{"hora": entrada["corte"], "precio": ultimo, "tipo": "CORTE"}],
            "objetivo_precio": None, "momento_objetivo": None,
            "incertidumbre": "No evaluada por el intérprete de prueba.",
            "fundamentos": [f"Medias móviles ({periodos}): el último valor está {', '.join(r.lower() for r in relaciones)}."],
            "invalidacion": [],
            "referencias_evidencia": [{"tecnica": "medias_moviles", "marco": medias["marco"], "corte": medias["corte"]}],
        }],
    }


INTERPRETES = {NOMBRE_PRUEBA: (prueba, VERSION_PRUEBA)}


# ---------------------------------------------------------------------------------------------------------
# Ollama (decisión 75, #55). Recibe lo mismo que el de prueba más la curva intradiaria reciente, las reglas de
# la estrategia y los parámetros. Devuelve el mismo contrato; el validador de Python lo revisa después.

NOMBRE_OLLAMA, VERSION_OLLAMA = "ollama", "1"

_PUNTO = {"type": "object", "properties": {"hora": {"type": "string"}, "precio": {"type": ["number", "null"]},
                                            "tipo": {"type": "string"}}, "required": ["hora", "precio", "tipo"]}
ESQUEMA = {
    "type": "object",
    "properties": {
        "estado": {"type": "string", "enum": ["COMPLETO", "PARCIAL", "INDETERMINADO"]},
        "motivo": {"type": ["string", "null"]},
        "escenarios": {"type": "array", "items": {"type": "object", "properties": {
            "id": {"type": "string"}, "principal": {"type": "boolean"},
            "direccion": {"type": "string", "enum": ["ALCISTA", "BAJISTA", "NEUTRA", "INDETERMINADA"]},
            "recorrido_temporal": {"type": "array", "items": _PUNTO},
            "objetivo_precio": {"type": ["number", "null"]}, "momento_objetivo": {"type": ["string", "null"]},
            "incertidumbre": {"type": "string"},
            "fundamentos": {"type": "array", "items": {"type": "string"}},
            "invalidacion": {"type": "array", "items": {"type": "string"}}},
            "required": ["id", "principal", "direccion", "recorrido_temporal", "objetivo_precio",
                         "momento_objetivo", "incertidumbre", "fundamentos", "invalidacion"]}},
    },
    "required": ["estado", "motivo", "escenarios"],
}

SISTEMA = """Sos el proyector (nivel 2) de Broker, un sistema de análisis intradiario de acciones argentinas.
Interpretás resultados de técnicas ya calculadas por Python y la curva intradiaria reciente, y proyectás el
recorrido probable del precio hasta el cierre de la rueda (18:00, hora de Buenos Aires).
Reglas obligatorias:
- Todos los precios están en PESOS, con hasta dos decimales (por ejemplo 1220.5). Respondé en la misma unidad
  y con la misma cantidad de cifras que el último precio: si el último es 36214.54, un objetivo cercano es 36300.
- Intención COMPRA: el objetivo_precio es el precio MÁS BAJO que esperás de acá al cierre (el mejor precio para
  comprar), NO un precio meta al que va a subir. Como el tramo empieza en el último precio, no puede ser mayor
  que el último precio: si esperás que solo suba, el objetivo es el último precio. Intención VENTA: el
  objetivo_precio es el precio MÁS ALTO que esperás de acá al cierre (el mejor precio para vender), no menor que
  el último precio. No combines extremos de escenarios distintos.
- Exactamente un escenario con principal=true. Agregá alternativas solo si están sustentadas.
- recorrido_temporal: puntos en orden cronológico; el primero es el corte con el último precio (tipo "CORTE").
  Las horas en formato ISO con zona -03:00, del mismo día y no después de las 18:00.
- No inventes indicadores, datos, horarios ni probabilidades. Si no hay un objetivo defendible, objetivo_precio
  null y estado PARCIAL; si la evidencia no alcanza para proyectar, estado INDETERMINADO sin escenarios.
- fundamentos: citá las técnicas o barras que usaste. invalidacion: qué precio o hecho invalida el escenario.
- No emitas órdenes ni recomendaciones de compra o venta: eso lo decide otro nivel.
Respondé SOLO el objeto JSON pedido."""


# Broker trabaja en centavos; al modelo se le habla en pesos porque con números de siete cifras se come dígitos
# (visto con YPFD: 3.600.000 centavos → objetivo 362.500). Se convierte a la ida y a la vuelta.
CLAVES_PRECIO = {"precio", "valor", "ultimo", "c", "objetivo_precio",
                 "macd", "macd_senal", "histograma", "histograma_anterior"}  # MACD: diferencias de precio


def a_pesos(x, clave=None):
    if isinstance(x, dict):
        return {k: a_pesos(v, k) for k, v in x.items()}
    if isinstance(x, list):
        return [a_pesos(v, clave) for v in x]
    if clave in CLAVES_PRECIO and isinstance(x, int) and not isinstance(x, bool):
        return x / 100
    return x


def a_centavos(x):
    if isinstance(x, bool) or x is None:
        return x
    if isinstance(x, (int, float)):
        return round(x * 100)
    return x


def _barras_recientes(datos, cantidad=36):
    barras = ((datos or {}).get("intradiaria") or {}).get("barras") or []
    return [{"hora": b["t"][11:16], "precio": b["c"] / 100, "volumen": b.get("v")} for b in barras[-cantidad:]]


def ollama(entrada, *, chat=None):
    """Igual contrato que `prueba`. `entrada` trae además config, datos (para la curva) y reglas."""
    from .. import ollama_cliente
    chat = chat or ollama_cliente.chat
    ultimo = (entrada.get("ultimo") or {}).get("precio")
    if ultimo is None or not entrada["tecnicas"]:
        return {"estado": "INDETERMINADO", "motivo": "No hay precio o técnicas válidas que interpretar.",
                "intencion": entrada["intencion"], "horizonte": entrada["horizonte"], "escenarios": []}
    sistema = SISTEMA
    reglas = [r for r in (entrada.get("reglas") or []) if r] + [i for i in (entrada.get("instrucciones") or []) if i]
    if reglas:
        sistema += "\nReglas de la estrategia vigente:\n" + "\n".join("- " + r for r in reglas)
    if entrada.get("noticias"):  # decisión 100: subgrafo de noticias de la empresa, armado por Python
        from ..nivel3.noticias import INSTRUCCION
        sistema += "\n" + INSTRUCCION
    usuario = {"intencion": entrada["intencion"], "horizonte": entrada["horizonte"], "corte": entrada["corte"],
               "instrumento": entrada["instrumento"], "ultimo": a_pesos(entrada["ultimo"]),
               "tecnicas": [{"tecnica": t["tecnica"], "marco": t["marco"], "resultado": a_pesos(t["resultado"])}
                            for t in entrada["tecnicas"]],
               "curva_intradiaria_reciente": _barras_recientes(entrada.get("datos"))}
    if entrada.get("noticias"):
        usuario["noticias"] = entrada["noticias"]
    salida, meta = chat(entrada["config"], sistema, usuario, ESQUEMA)
    if not isinstance(salida, dict):
        raise TypeError("Ollama no devolvió un objeto.")
    escenarios = salida.get("escenarios") or []
    for e in escenarios:
        if not isinstance(e, dict):
            continue
        e.setdefault("referencias_evidencia", [{"tecnica": t["tecnica"], "marco": t["marco"]} for t in entrada["tecnicas"]])
        e["objetivo_precio"] = a_centavos(e.get("objetivo_precio"))
        for punto in e.get("recorrido_temporal") or []:
            if isinstance(punto, dict):
                punto["precio"] = a_centavos(punto.get("precio"))
        objetivo = e.get("objetivo_precio")
        # un objetivo a más de la mitad o el doble del precio casi seguro confunde pesos con centavos
        if isinstance(objetivo, int) and not isinstance(objetivo, bool) and not (ultimo / 2 <= objetivo <= ultimo * 2):
            raise ValueError(f"Objetivo {objetivo} fuera de rango para el precio {ultimo}: posible error de unidades.")
    # la intención y el horizonte son los pedidos; el modelo no los elige
    return {"estado": salida.get("estado"), "motivo": salida.get("motivo"), "intencion": entrada["intencion"],
            "horizonte": entrada["horizonte"], "escenarios": escenarios, "ollama": meta}


INTERPRETES[NOMBRE_OLLAMA] = (ollama, VERSION_OLLAMA)


# Gemini (decisión 90): mismo intérprete, mismo contrato y mismas validaciones; cambia solo a quién se consulta.
NOMBRE_GEMINI, VERSION_GEMINI = "gemini", "1"


def gemini(entrada):
    from .. import gemini_cliente
    return ollama(entrada, chat=gemini_cliente.chat)


INTERPRETES[NOMBRE_GEMINI] = (gemini, VERSION_GEMINI)


# Python (decisión 120): interpreta las técnicas sin IA, con las reglas de la estrategia vigente.
from . import python as _python

INTERPRETES[_python.NOMBRE] = (_python.interpretar, _python.VERSION)
