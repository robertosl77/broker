"""Cliente mínimo de Ollama (decisión 75, #55).

Usa la API local de Ollama (`POST /api/chat`) sin transmisión, con temperatura 0 y salida JSON forzada por un
esquema (`format`). La dirección, el modelo y el tiempo máximo salen de los parámetros de la aplicación, así
que pasar de la PC a la VM no toca el código. Sin esquema (`None`, decisión 155) el usuario va como texto y se
devuelve el texto tal cual: la gramática del JSON suma decenas de segundos en la PC. Cualquier falla se informa con una excepción: quien llama la
registra como incidencia crítica (I-040). No reintenta: un corte no espera más que el tiempo máximo."""

import json
import time

import requests


class OllamaError(RuntimeError):
    pass


def chat(config, sistema, usuario, esquema, *, post=requests.post):
    """Devuelve (objeto JSON de la respuesta —o su texto, si no hay esquema—, metadatos {modelo, segundos, tokens})."""
    en_texto = esquema is None
    modelo = config.get("ollama.modelo")
    if not modelo:
        raise OllamaError("El modelo de Ollama está sin definir en «Parámetros».")
    url = (config.get("ollama.url") or "http://127.0.0.1:11434").rstrip("/") + "/api/chat"
    # think=False: los modelos con razonamiento visible (por ejemplo granite4.2) responden más rápido sin él
    cuerpo = {"model": modelo, "stream": False, "think": False,
              "options": {"temperature": 0, "num_ctx": config.get("ollama.contexto") or 8192},
              "messages": [{"role": "system", "content": sistema},
                           {"role": "user", "content": usuario if en_texto else json.dumps(usuario, ensure_ascii=False)}]}
    if en_texto:
        cuerpo["keep_alive"] = f"{max(15, (config.get('nivel4.frecuencia_cortes_min') or 10) + 5)}m"  # hasta el corte siguiente: sin esto Ollama descarga el modelo a los 5
    else:
        cuerpo["format"] = esquema
    inicio = time.monotonic()
    try:
        r = post(url, json=cuerpo, timeout=config.get("ollama.tiempo_maximo_s") or 120)
    except requests.Timeout as e:
        raise OllamaError(f"Ollama no respondió dentro de {config.get('ollama.tiempo_maximo_s')} s.") from e
    except requests.RequestException as e:
        raise OllamaError(f"No se pudo conectar con Ollama en {url}: {type(e).__name__}.") from e
    if r.status_code == 400 and "think" in (getattr(r, "text", "") or "").lower():
        # el modelo no admite la opción de razonamiento: se repite una sola vez sin ella
        cuerpo.pop("think")
        try:
            r = post(url, json=cuerpo, timeout=config.get("ollama.tiempo_maximo_s") or 120)
        except requests.RequestException as e:
            raise OllamaError(f"No se pudo conectar con Ollama en {url}: {type(e).__name__}.") from e
    if r.status_code == 404:
        raise OllamaError(f"Ollama no tiene el modelo «{modelo}». Descargarlo con «ollama pull {modelo}».")
    if r.status_code != 200:
        raise OllamaError(f"Ollama respondió {r.status_code}.")
    try:
        datos = r.json()
        texto = datos["message"]["content"]
        if "</think>" in texto:  # algunos modelos anteponen su razonamiento aunque se pida JSON
            texto = texto.rsplit("</think>", 1)[1]
        contenido = texto if en_texto else json.loads(texto)
    except (ValueError, KeyError, TypeError) as e:
        raise OllamaError("La respuesta de Ollama no se pudo leer." if en_texto else "La respuesta de Ollama no es JSON válido.") from e
    meta = {"modelo": modelo, "segundos": round(time.monotonic() - inicio, 2),
            "tokens": {"entrada": datos.get("prompt_eval_count"), "salida": datos.get("eval_count")}}
    return contenido, meta
