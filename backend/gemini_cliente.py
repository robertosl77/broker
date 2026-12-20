"""Cliente de Gemini para los niveles 2 y 3 (decisión 90, idea I-065).

Misma firma que `ollama_cliente.chat`: (config, sistema, usuario, esquema) → (objeto JSON, metadatos). Así los
niveles 2 y 3 usan exactamente las mismas instrucciones, el mismo esquema y las mismas validaciones con
cualquiera de los dos motores. Usa la conexión de IA central que configuró el dueño en Parámetros › Sistema ›
Inteligencia artificial (la misma del grafo de noticias)
(su clave y su modelo); la clave se lee de la base en cada consulta y nunca pasa por la configuración, que
queda registrada en el log. La cuota de Gemini es por proyecto de Google y se comparte con las noticias.
Cualquier falla se informa con una excepción: quien llama la registra como incidencia crítica (I-040)."""

import json
import time

import requests


class GeminiError(RuntimeError):
    pass


def conexion():
    """(clave, modelo) de la conexión central activa. Solo lectura."""
    from .news import candidates, cipher
    from .store import connect
    with connect().connect() as c:
        filas = candidates(c)
    if not filas:
        raise GeminiError("No hay una conexión de IA activa: la configura el dueño en Parámetros › Inteligencia artificial.")
    if filas[0]["provider"] != "GEMINI":
        raise GeminiError("La conexión de IA activa no es de Gemini.")
    try:
        return cipher().decrypt(filas[0]["secret"].encode()).decode(), filas[0]["model"]
    except Exception as e:  # clave ilegible: se informa sin mostrarla
        raise GeminiError("No se pudo leer la clave de Gemini guardada.") from e


def detalle_cuota(r):
    """Texto de una respuesta 429: qué límite se agotó (por minuto o por día) y cuándo reintentar, si Google lo
    informa. Siempre empieza igual para que el panel lo reconozca como falta de cuota."""
    texto, espera, periodo = "Gemini sin cuota (429)", None, None
    try:
        for d in (r.json().get("error") or {}).get("details") or []:
            if d.get("retryDelay"):
                espera = d["retryDelay"]
            for v in d.get("violations") or []:
                q = v.get("quotaId") or ""
                periodo = periodo or ("por día" if "PerDay" in q else "por minuto" if "PerMinute" in q else None)
    except (ValueError, AttributeError, TypeError):
        pass
    if periodo:
        texto += f": se agotó el límite {periodo}"
    if espera:
        texto += f"; Google indica reintentar en {espera}"
    return texto + "."


def chat(config, sistema, usuario, esquema, *, post=requests.post, credenciales=None):
    key, modelo = credenciales or conexion()
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{modelo}:generateContent"
    cuerpo = {"systemInstruction": {"parts": [{"text": sistema}]},
              "contents": [{"role": "user", "parts": [{"text": json.dumps(usuario, ensure_ascii=False)}]}],
              "generationConfig": {"temperature": 0, "responseMimeType": "application/json",
                                   "responseJsonSchema": esquema}}
    tiempo = config.get("ollama.tiempo_maximo_s") or 120
    inicio = time.monotonic()

    def enviar():
        try:
            return post(url, headers={"x-goog-api-key": key}, json=cuerpo, timeout=tiempo)
        except requests.Timeout as e:
            raise GeminiError(f"Gemini no respondió dentro de {tiempo} s.") from e
        except requests.RequestException as e:
            raise GeminiError(f"No se pudo conectar con Gemini: {type(e).__name__}.") from e

    r = enviar()
    if r.status_code == 400 and "responseJsonSchema" in (getattr(r, "text", "") or ""):
        # versión de la API sin esquema JSON: se pide JSON y el esquema va en las instrucciones (una sola vez)
        cuerpo["generationConfig"].pop("responseJsonSchema")
        cuerpo["systemInstruction"]["parts"][0]["text"] += "\nEsquema JSON de la respuesta:\n" + json.dumps(esquema)
        r = enviar()
    if r.status_code == 429:
        raise GeminiError(detalle_cuota(r))
    if r.status_code in (401, 403):
        raise GeminiError(f"Gemini rechazó la clave ({r.status_code}).")
    if r.status_code != 200:
        raise GeminiError(f"Gemini respondió {r.status_code}.")
    try:
        datos = r.json()
        candidato = datos["candidates"][0]
        texto = "".join(p.get("text", "") for p in candidato["content"]["parts"] if not p.get("thought"))
        contenido = json.loads(texto)
    except (ValueError, KeyError, IndexError, TypeError) as e:
        raise GeminiError("La respuesta de Gemini no es JSON válido.") from e
    uso = datos.get("usageMetadata") or {}
    meta = {"motor": "gemini", "modelo": modelo, "segundos": round(time.monotonic() - inicio, 2),
            "tokens": {"entrada": uso.get("promptTokenCount"), "salida": uso.get("candidatesTokenCount")}}
    return contenido, meta
