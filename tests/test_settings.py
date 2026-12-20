"""Parámetros editables desde la aplicación: valores iniciales, validación y permisos."""

from test_news_cycle import setup as news_setup  # noqa: F401
import pytest


@pytest.fixture
def setup(news_setup):  # noqa: F811
    return news_setup


def by_key(body):
    return {i["key"]: i for i in body["items"]}


def test_los_valores_iniciales_son_los_acordados_y_lo_no_definido_queda_vacio(setup):
    db, account, provider, api = setup
    items = by_key(api.get("/api/settings").json())
    assert items["nivel3.cantidad_maxima_compra"]["value"] == 1
    assert items["nivel3.horizonte_intradia"]["value"] is True
    assert "nivel3.delta_minimo_neto" not in items  # el delta es de la estrategia (I-034), no un parámetro global
    assert items["nivel3.comision_compra_pct"]["value"] == 0.6655  # ESTIMADO con la tabla pública de IOL
    assert items["simulador.participacion_volumen_pct"]["value"] == 10


def test_solo_el_administrador_cambia_y_se_validan_los_tipos(setup, monkeypatch):
    db, account, provider, api = setup
    monkeypatch.setenv("BROKER_AI_ADMIN_EMAILS", "nobody@example.test")
    assert api.post("/api/settings", json={"key": "nivel3.cantidad_maxima_compra", "value": 2}).status_code == 403
    monkeypatch.setenv("BROKER_AI_ADMIN_EMAILS", "approved@example.test")
    assert api.post("/api/settings", json={"key": "nada", "value": 1}).status_code == 404
    assert api.post("/api/settings", json={"key": "nivel3.cantidad_maxima_compra", "value": -5}).status_code == 400
    assert api.post("/api/settings", json={"key": "nivel3.comision_compra_pct", "value": 120}).status_code == 400
    assert api.post("/api/settings", json={"key": "nivel3.horizonte_intradia", "value": 3}).status_code == 400
    body = api.post("/api/settings", json={"key": "nivel3.cantidad_maxima_compra", "value": 2}).json()
    assert by_key(body)["nivel3.cantidad_maxima_compra"]["value"] == 2
    body = api.post("/api/settings", json={"key": "nivel3.comision_compra_pct", "value": None}).json()
    assert by_key(body)["nivel3.comision_compra_pct"]["value"] is None
