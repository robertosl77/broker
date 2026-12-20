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
        if code != 200:
            raise NewsError(
                f"Respuesta HTTP {code}; revisar modelo o disponibilidad.", "error"
            )
        return response.json()
    except (requests.RequestException, ValueError):
        raise NewsError(
            "No se obtuvo una respuesta válida del proveedor.", "network"
        ) from None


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
            return "".join(
                p.get("text", "")
                for p in candidate["content"]["parts"]
                if not p.get("thought")
            ), candidate.get("groundingMetadata", {})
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
            return normalize(parts, "annotations", "url_citation", offsets=True)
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
            return normalize(parts, "citations", "web_search_result_location")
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
