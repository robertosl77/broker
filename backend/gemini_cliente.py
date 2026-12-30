"""Cliente de Gemini para los niveles 2 y 3 (decisión 90, idea I-065).

Misma firma que `ollama_cliente.chat`: (config, sistema, usuario, esquema) → (objeto JSON, metadatos). Así los
niveles 2 y 3 usan exactamente las mismas instrucciones, el mismo esquema y las mismas validaciones con
cualquiera de los dos motores. Usa la conexión de IA central que configuró el dueño en Parámetros › Sistema ›
Motor de interpretación (la misma del grafo de noticias)
(su clave y su modelo); la clave se lee de la base en cada consulta y nunca pasa por la configuración, que
queda registrada en el log. La cuota de Gemini es por proyecto de Google y se comparte con las noticias.
Cualquier falla se informa con una excepción: quien llama la registra como incidencia crítica (I-040).

Varias claves (decisión 107): se usan en el orden en que el dueño las cargó. Si Google rechaza una por cuota
(429) o por credencial (401/403), esa clave queda en espera y la misma consulta sigue con la siguiente. Solo si
ninguna responde se informa la falla. Otras fallas (tiempo agotado, respuesta inválida) no cambian de clave."""

import json
import time

import requests


class GeminiError(RuntimeError):
    pass


def conexiones():
    """[(id, número, clave, modelo)] de las conexiones de Gemini que no están en espera, en orden. Solo lectura."""
    from .news import candidates, cipher, usable
    from .store import connect
    with connect().connect() as c:
        todas = [f for f in candidates(c) if f["provider"] == "GEMINI"]
    if not todas:
        raise GeminiError("No hay una conexión de Gemini activa: la configura el dueño en Parámetros › Motor de interpretación.")
    numero = {f["id"]: i + 1 for i, f in enumerate(todas)}
    libres = usable(todas)
    if not libres:
        raise GeminiError("Gemini sin cuota (429): todas las claves están en espera de renovación.")
    salida = []
    for f in libres:
        try:
            salida.append((f["id"], numero[f["id"]], cipher().decrypt(f["secret"].encode()).decode(), f["model"]))
        except Exception:  # noqa: BLE001, S112 - clave ilegible: se saltea sin mostrarla
            continue
    if not salida:
        raise GeminiError("No se pudo leer ninguna clave de Gemini guardada.")
    return salida


def espera_segundos(r):
    """Cuánto dejar descansar una clave sin cuota: lo que indica Google; si no, un minuto para el límite por
    minuto y una hora en otro caso (el límite diario se renueva a la medianoche del Pacífico)."""
    try:
        for d in (r.json().get("error") or {}).get("details") or []:
            if d.get("retryDelay"):
                return max(1, int(float(str(d["retryDelay"]).rstrip("s"))) + 1)
            for v in d.get("violations") or []:
                if "PerMinute" in (v.get("quotaId") or ""):
                    return 60
    except (ValueError, AttributeError, TypeError):
        pass
    return 3600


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


class _Rechazo(Exception):
    """La clave fue rechazada por cuota o credencial: se prueba la siguiente."""

    def __init__(self, texto, segundos, estado):
        super().__init__(texto)
        self.segundos, self.estado = segundos, estado


def chat(config, sistema, usuario, esquema, *, post=requests.post, credenciales=None):
    from .news import cool_down
    claves = [(None, 1, *credenciales)] if credenciales else conexiones()
    rechazos = []
    for ident, numero, key, modelo in claves:
        try:
            contenido, meta = _consultar(config, sistema, usuario, esquema, post, key, modelo)
        except _Rechazo as e:
            if ident is not None:
                cool_down(ident, e.segundos, e.estado, str(e))
            rechazos.append(f"clave {numero}: {e}")
            continue
        if rechazos:
            meta["cambio_de_clave"] = rechazos
        meta["clave"] = numero
        return contenido, meta
    texto = rechazos[-1].split(": ", 1)[1] if len(rechazos) == 1 else "; ".join(rechazos)
    prefijo = "" if texto.startswith("Gemini") else "Gemini sin cuota (429) en todas las claves: "
    raise GeminiError(prefijo + texto)


def _consultar(config, sistema, usuario, esquema, post, key, modelo):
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
        raise _Rechazo(detalle_cuota(r), espera_segundos(r), "quota")
    if r.status_code in (401, 403):
        raise _Rechazo(f"Gemini rechazó la clave ({r.status_code}).", 3600, "credentials")
    if r.status_code == 404:
        raise GeminiError(f"Gemini respondió 404: la clave no tiene acceso al modelo {modelo}.")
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
