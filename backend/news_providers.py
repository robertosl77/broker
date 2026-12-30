"""Adaptadores exclusivos de noticias: fuentes verificables y JSON común."""

import requests

PROVIDERS = {
    "GEMINI": {"label": "Google Gemini", "model": "gemini-3.5-flash-lite"},
    "OPENAI": {"label": "OpenAI", "model": "gpt-5-mini"},
    "ANTHROPIC": {"label": "Anthropic Claude", "model": "claude-sonnet-4-6"},
}


class NewsError(Exception):
    def __init__(self, message, code="error"):
        super().__init__(message)
        self.code = code


def post(url, headers, body):
    try:
        response = requests.post(
            url, headers=headers, json=body, timeout=(5, 45), allow_redirects=False
        )
        code = response.status_code
        if code == 429:
            raise NewsError("Cuota o límite de solicitudes alcanzado.", "quota")
        if code in (401, 403):
            raise NewsError("Credencial inválida o sin permisos.", "credentials")
        if code == 402:
            raise NewsError("Crédito o facturación insuficiente.", "quota")
        if code == 404:
            # el catálogo puede listar un modelo que Google ya no abre a proyectos nuevos (decisión 251)
            raise NewsError("Esta clave no tiene acceso al modelo elegido.", "model")
        if code != 200:
            raise NewsError(
                f"Respuesta HTTP {code}; revisar modelo o disponibilidad.", "error"
            )
        return response.json()
    except (requests.RequestException, ValueError):
        raise NewsError(
            "No se obtuvo una respuesta válida del proveedor.", "network"
        ) from None


def catalog_error(response, provider):
    """Interpretar únicamente códigos conocidos; no devolver cuerpos ni cabeceras."""
    status = response.status_code
    label = PROVIDERS[provider]["label"]
    try:
        error = response.json().get("error", {})
        reasons = {
            item.get("reason")
            for item in error.get("details", [])
            if isinstance(item, dict) and isinstance(item.get("reason"), str)
        }
        if provider == "GEMINI":
            if "API_KEY_INVALID" in reasons:
                return NewsError(
                    f"{label} rechazó la API key: verificá que esté completa y vigente.",
                    "credentials",
                )
            if reasons & {
                "API_KEY_SERVICE_BLOCKED",
                "API_KEY_HTTP_REFERRER_BLOCKED",
                "API_KEY_IP_ADDRESS_BLOCKED",
                "SERVICE_DISABLED",
            }:
                return NewsError(
                    f"{label} rechazó el acceso: revisá los permisos y restricciones de la Generative Language API.",
                    "credentials",
                )
            if "ACCESS_TOKEN_TYPE_UNSUPPORTED" in reasons:
                return NewsError(
                    f"{label} no reconoció la credencial. Si es nueva, esperá un minuto y volvé a intentar.",
                    "credentials",
                )
            if error.get("status") == "FAILED_PRECONDITION":
                return NewsError(
                    f"{label} exige una condición previa del proyecto; revisá el estado de la cuenta en AI Studio."
                )
    except (ValueError, TypeError, AttributeError):
        pass
    if status in (401, 403):
        return NewsError(
            f"{label} rechazó la credencial o sus permisos (HTTP {status}).",
            "credentials",
        )
    if status == 429:
        return NewsError(
            f"{label}: límite de solicitudes alcanzado (HTTP 429).", "quota"
        )
    if status == 402:
        return NewsError(
            f"{label}: crédito o facturación insuficiente (HTTP 402).", "quota"
        )
    return NewsError(f"{label} no devolvió el catálogo (HTTP {status}).")


def list_models(provider, key):
    """Catálogo en vivo; no ejecuta una generación ni expone la clave."""
    options = {
        "GEMINI": (
            "https://generativelanguage.googleapis.com/v1beta/models",
            {"x-goog-api-key": key},
            {"pageSize": 100},
        ),
        "OPENAI": (
            "https://api.openai.com/v1/models",
            {"Authorization": f"Bearer {key}"},
            {},
        ),
        "ANTHROPIC": (
            "https://api.anthropic.com/v1/models",
            {"x-api-key": key, "anthropic-version": "2023-06-01"},
            {"limit": 100},
        ),
    }
    url, headers, params = options[provider]
    result = {}
    try:
        for _ in range(10):
            response = requests.get(
                url,
                headers=headers,
                params=params,
                timeout=(5, 15),
                allow_redirects=False,
            )
            if response.status_code != 200:
                raise catalog_error(response, provider)
            payload = response.json()
            for row in payload["models" if provider == "GEMINI" else "data"]:
                if provider == "GEMINI":
                    identifier = row["name"].removeprefix("models/")
                    if not identifier.startswith(
                        "gemini"
                    ) or "generateContent" not in row.get(
                        "supportedGenerationMethods", []
                    ):
                        continue
                    if any(
                        x in identifier
                        for x in (
                            "embedding",
                            "imagen",
                            "image",
                            "tts",
                            "veo",
                            "live",
                            "audio",
                        )
                    ):
                        continue
                    label = row.get("displayName") or identifier
                else:
                    identifier = row["id"]
                    if provider == "OPENAI" and (
                        not identifier.startswith(
                            ("gpt-", "o1", "o3", "o4", "o5", "chatgpt-")
                        )
                        or any(
                            x in identifier
                            for x in (
                                "embedding",
                                "tts",
                                "audio",
                                "realtime",
                                "transcribe",
                                "image",
                                "search",
                                "moderation",
                                "instruct",
                                "codex",
                            )
                        )
                    ):
                        continue
                    label = row.get("display_name") or identifier
                result[identifier] = {"id": identifier, "label": label}
            if provider == "GEMINI" and payload.get("nextPageToken"):
                params["pageToken"] = payload["nextPageToken"]
            elif (
                provider == "ANTHROPIC"
                and payload.get("has_more")
                and payload.get("last_id")
            ):
                params["after_id"] = payload["last_id"]
            else:
                break
    except requests.exceptions.SSLError:
        raise NewsError(
            "No se pudo verificar el certificado TLS del proveedor. Revisá la configuración de confianza de la red.",
            "network",
        ) from None
    except requests.exceptions.Timeout:
        raise NewsError("El proveedor no respondió a tiempo.", "network") from None
    except requests.RequestException:
        raise NewsError(
            "No se pudo conectar con el proveedor. Revisá la conexión a Internet.",
            "network",
        ) from None
    except (ValueError, KeyError, TypeError, AttributeError):
        raise NewsError(
            "El proveedor devolvió un catálogo con formato inesperado."
        ) from None
    return sorted(result.values(), key=lambda x: x["label"].lower())


def request_model(key, prompt, grounded=False, provider="GEMINI", model=None):
    """Normalizar citas reales de cada API al contrato común del grafo."""
    model = model or PROVIDERS[provider]["model"]
    try:
        if provider == "GEMINI":
            body = {"contents": [{"parts": [{"text": prompt}]}]}
            if grounded:
                body["tools"] = [{"google_search": {}}]
            else:
                body["generationConfig"] = {"responseMimeType": "application/json"}
            payload = post(
                f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                {"x-goog-api-key": key},
                body,
            )
            candidate = payload["candidates"][0]
            if candidate.get("finishReason") != "STOP":
                raise NewsError("El proveedor no completó la respuesta.")
            meta = dict(candidate.get("groundingMetadata") or {})
            # Prueba de que la búsqueda se ejecutó, aunque no haya resultados.
            meta["searched"] = bool(grounded and meta.get("webSearchQueries"))
            return "".join(
                p.get("text", "")
                for p in candidate["content"]["parts"]
                if not p.get("thought")
            ), meta
        if provider == "OPENAI":
            body = {
                "model": model,
                "input": prompt,
                "store": False,
                "max_output_tokens": 6000,
            }
            if grounded:
                body["tools"] = [{"type": "web_search"}]
                body["tool_choice"] = "required"
            else:
                body["text"] = {"format": {"type": "json_object"}}
            payload = post(
                "https://api.openai.com/v1/responses",
                {"Authorization": f"Bearer {key}"},
                body,
            )
            if payload.get("status") != "completed":
                raise NewsError("El proveedor no completó la respuesta.")
            parts = [
                p
                for item in payload["output"]
                if item["type"] == "message"
                for p in item["content"]
                if p["type"] == "output_text"
            ]
            if grounded and not any(
                item["type"] == "web_search_call" and item.get("status") == "completed"
                for item in payload["output"]
            ):
                raise NewsError("No se confirmó una búsqueda real.")
            text, meta = normalize(parts, "annotations", "url_citation", offsets=True)
            meta["searched"] = bool(grounded)  # ya se exigió web_search_call completado
            return text, meta
        if provider == "ANTHROPIC":
            body = {
                "model": model,
                "max_tokens": 6000,
                "messages": [{"role": "user", "content": prompt}],
            }
            if grounded:
                body["tools"] = [
                    {"type": "web_search_20250305", "name": "web_search", "max_uses": 4}
                ]
            payload = post(
                "https://api.anthropic.com/v1/messages",
                {"x-api-key": key, "anthropic-version": "2023-06-01"},
                body,
            )
            if payload.get("stop_reason") != "end_turn":
                raise NewsError("El proveedor no completó la respuesta.")
            parts = [p for p in payload["content"] if p["type"] == "text"]
            text, meta = normalize(parts, "citations", "web_search_result_location")
            meta["searched"] = bool(grounded) and any(
                p["type"] == "web_search_tool_result"
                and not (isinstance(p.get("content"), dict)
                         and p["content"].get("type") == "web_search_tool_result_error")
                for p in payload["content"]
            )
            return text, meta
        raise NewsError("Proveedor no admitido.")
    except (ValueError, KeyError, IndexError, TypeError, AttributeError):
        raise NewsError("Formato de respuesta inesperado del proveedor.") from None


def normalize(parts, annotation_field, annotation_type, offsets=False):
    chunks, supports, texts = [], [], []
    for part in parts:
        text = part.get("text", "")
        texts.append(text)
        for citation in part.get(annotation_field) or []:
            if citation.get("type") != annotation_type:
                continue
            if offsets:
                start, end = citation.get("start_index"), citation.get("end_index")
                if (
                    not isinstance(start, int)
                    or not isinstance(end, int)
                    or not 0 <= start < end <= len(text)
                ):
                    continue
                segment = text[start:end]
            else:
                segment = text
            if not segment.strip():
                continue
            chunks.append(
                {"web": {"uri": citation.get("url"), "title": citation.get("title")}}
            )
            supports.append(
                {
                    "segment": {"text": segment},
                    "groundingChunkIndices": [len(chunks) - 1],
                }
            )
    return "\n".join(texts), {"groundingChunks": chunks, "groundingSupports": supports}
