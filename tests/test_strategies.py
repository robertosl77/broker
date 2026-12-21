"""Vigencias de estrategia: una sola activa, cierre de la anterior, historial y permisos."""

import json
import shutil

import pytest
from test_news_cycle import setup as news_setup  # noqa: F401

from backend import strategies


@pytest.fixture
def setup(news_setup):  # noqa: F811
    return news_setup


@pytest.fixture
def two(tmp_path, monkeypatch):
    for name in ("murphy", "otro"):
        shutil.copy(strategies.CARPETA / "murphy.json", tmp_path / f"{name}.json")
    data = json.loads((tmp_path / "otro.json").read_text(encoding="utf-8"))
    data["identificacion"].update(id="otro", autor="Otro autor", version="0.2.0")
    (tmp_path / "otro.json").write_text(json.dumps(data), encoding="utf-8")
    shutil.copy(strategies.CARPETA / "template_estrategia.json", tmp_path / "template_estrategia.json")
    monkeypatch.setattr(strategies, "CARPETA", tmp_path)


def test_sin_eleccion_rige_la_unica_disponible_y_el_template_no_es_estrategia(setup, two):
    db, account, provider, api = setup
    body = api.get("/api/strategies").json()
    assert [s["id"] for s in body["available"]] == ["murphy", "otro"]
    assert body["active"]["id"] == "murphy" and body["active"]["default"] is True and body["history"] == []


def test_solo_el_administrador_cambia_la_estrategia(setup, two, monkeypatch):
    db, account, provider, api = setup
    monkeypatch.setenv("BROKER_AI_ADMIN_EMAILS", "nobody@example.test")
    assert api.post("/api/strategies/activate", json={"id": "otro"}).status_code == 403
    assert api.get("/api/strategies").json()["admin"] is False


def test_cambiar_cierra_la_anterior_abre_la_nueva_y_conserva_historial(setup, two, monkeypatch):
    db, account, provider, api = setup
    monkeypatch.setenv("BROKER_AI_ADMIN_EMAILS", "approved@example.test")
    assert api.post("/api/strategies/activate", json={"id": "murphy"}).json()["active"]["id"] == "murphy"
    assert api.post("/api/strategies/activate", json={"id": "murphy"}).status_code == 409
    assert api.post("/api/strategies/activate", json={"id": "nada"}).status_code == 400
    body = api.post("/api/strategies/activate", json={"id": "otro"}).json()
    assert body["active"]["id"] == "otro" and body["active"]["version"] == "0.2.0" and not body["active"]["default"]
    first, second = body["history"][1], body["history"][0]
    assert first["strategy_id"] == "murphy" and first["end_at"] == second["start_at"]
    assert second["end_at"] is None and second["changed_by"] == account
    with db.connect() as c:
        assert strategies.active(c)["identificacion"]["id"] == "otro"
        assert strategies.active(c, first["start_at"])["identificacion"]["id"] == "murphy"
