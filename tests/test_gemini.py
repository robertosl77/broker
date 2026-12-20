"""Gemini como motor de los niveles 2 y 3 (decisión 90). Sin conexión real. Datos ficticios."""

import json

import pytest
from test_nivel3 import CONFIG, nivel2
from test_nivel3_ollama import acc, decidir  # noqa: F401 - fixture y ayudante compartidos

from backend import gemini_cliente
from backend.nivel2.interprete import INTERPRETES
from backend.nivel3.proponente import PROPONENTES


class Respuesta:
    def __init__(self, status, cuerpo=None, text=""):
        self.status_code, self._cuerpo, self.text = status, cuerpo, text

    def json(self):
        return self._cuerpo


def ok(objeto):
    return Respuesta(200, {"candidates": [{"content": {"parts": [{"text": json.dumps(objeto)}]}}],
                           "usageMetadata": {"promptTokenCount": 10, "candidatesTokenCount": 5}})


def test_cliente_arma_la_consulta_y_devuelve_tiempos():
    enviados = []

    def post(url, headers, json, timeout):
        enviados.append((url, headers, json))
        return ok({"a": 1})
    salida, meta = gemini_cliente.chat({}, "sistema", {"x": 1}, {"type": "object"}, post=post, credenciales=("k", "m-lite"))
    url, headers, cuerpo = enviados[0]
    assert salida == {"a": 1} and meta["motor"] == "gemini" and meta["tokens"] == {"entrada": 10, "salida": 5}
    assert url.endswith("/models/m-lite:generateContent") and headers == {"x-goog-api-key": "k"}
    assert cuerpo["generationConfig"]["responseJsonSchema"] == {"type": "object"}
    assert cuerpo["systemInstruction"]["parts"][0]["text"] == "sistema"


def test_cliente_sin_esquema_reintenta_una_vez_y_explica_errores():
    respuestas = [Respuesta(400, text="Unknown name responseJsonSchema"), ok({"b": 2})]
    cuerpos = []

    def post(url, headers, json, timeout):
        cuerpos.append(json)
        return respuestas.pop(0)
    salida, _ = gemini_cliente.chat({}, "s", {}, {"type": "object"}, post=post, credenciales=("k", "m"))
    assert salida == {"b": 2} and "responseJsonSchema" not in cuerpos[1]["generationConfig"]
    for status, texto in ((429, "sin cuota"), (403, "clave"), (500, "500")):
        with pytest.raises(gemini_cliente.GeminiError, match=texto):
            gemini_cliente.chat({}, "s", {}, {}, post=lambda *a, s=status, **k: Respuesta(s), credenciales=("k", "m"))
    with pytest.raises(gemini_cliente.GeminiError, match="JSON"):
        gemini_cliente.chat({}, "s", {}, {}, post=lambda *a, **k: Respuesta(200, {"candidates": []}), credenciales=("k", "m"))


def test_sin_conexion_central_es_un_error_claro(db, acc, monkeypatch):  # noqa: F811
    from backend import store
    monkeypatch.setattr(store, "connect", lambda: db)
    with pytest.raises(gemini_cliente.GeminiError, match="Grafo de noticias"):
        gemini_cliente.conexion()


def test_nivel_3_con_gemini_usa_el_mismo_contrato(db, acc, monkeypatch):  # noqa: F811
    assert "gemini" in INTERPRETES and "gemini" in PROPONENTES
    nivel2(monkeypatch, objetivo=950, salida=1100)
    monkeypatch.setattr(gemini_cliente, "chat", lambda config, sistema, usuario, esquema: (
        {"accion": "COMPRAR", "modalidad": "PROGRAMADA", "precio": 9.5, "cantidad": 1, "lote": None,
         "motivo": "Compra en el mínimo previsto.", "fundamentos": []}, {"motor": "gemini", "modelo": "m"}))
    r = decidir(db, acc, config={**CONFIG, "nivel3.proponente": "gemini"})
    assert (r["accion"], r["precio_limite"], r["proponente"]["nombre"]) == ("COMPRAR", 950, "gemini")
    assert r["propuesta_original"]["ollama"]["motor"] == "gemini"


def test_429_dice_que_limite_se_agoto_y_cuando_reintentar():
    cuerpo = {"error": {"code": 429, "details": [
        {"@type": "type.googleapis.com/google.rpc.QuotaFailure",
         "violations": [{"quotaId": "GenerateRequestsPerDayPerProjectPerModel-FreeTier"}]},
        {"@type": "type.googleapis.com/google.rpc.RetryInfo", "retryDelay": "37s"}]}}
    with pytest.raises(gemini_cliente.GeminiError) as e:
        gemini_cliente.chat({}, "s", {}, {}, post=lambda *a, **k: Respuesta(429, cuerpo), credenciales=("k", "m"))
    assert str(e.value) == "Gemini sin cuota (429): se agotó el límite por día; Google indica reintentar en 37s."


def test_corte_interrumpido_por_cuota_deja_un_aviso_visible():
    from backend.simulation import aviso_ia
    caida = {"estado": "INTERRUMPIDA", "instrumento": "EDN",
             "motivo": "Falló el nivel 2: GeminiError: Gemini sin cuota (429): se agotó el límite por minuto."}
    aviso = aviso_ia([{"estado": "DECIDIDA"}, caida], "2026-12-18 10:40")
    assert aviso["kind"] == "cuota" and "10:40" in aviso["text"] and "Ollama" in aviso["text"]
    assert aviso_ia([{"estado": "DECIDIDA"}], "2026-12-18 10:40") is None
    otro = aviso_ia([{**caida, "motivo": "Falló el nivel 2: OllamaError: no responde"}], "2026-12-18 10:50")
    assert otro["kind"] == "motor" and "EDN" in otro["text"]
