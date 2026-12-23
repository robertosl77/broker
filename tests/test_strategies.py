"""Vigencias de estrategia: una sola activa, cierre de la anterior, historial y permisos."""

import json
import shutil

import pytest
from test_news_cycle import setup as news_setup  # noqa: F401

from backend import store, strategies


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


def test_cada_cuenta_elige_la_suya_sin_cambiar_la_de_las_demas(setup, two, monkeypatch):
    """Decisión 168: no hace falta ser el dueño, y quien no eligió sigue con la que regía para todas."""
    db, account, provider, api = setup
    monkeypatch.setenv("BROKER_AI_ADMIN_EMAILS", "nobody@example.test")
    with db.begin() as c:
        c.execute(store.accounts.insert().values(id="b", google_sub="b", email="b@example.test"))
        c.execute(store.strategy_terms.insert().values(strategy_id="otro", version="0.2.0", horizon="INTRADIA", start_at=1000, changed_by="b"))
    heredada = api.get("/api/strategies").json()
    assert heredada["active"]["id"] == "otro" and [h["end_at"] for h in heredada["history"]] == [None]
    propia = api.post("/api/strategies/activate", json={"id": "murphy"}).json()
    assert propia["active"]["id"] == "murphy"
    assert [(h["strategy_id"], h["end_at"]) for h in propia["history"]] == [("murphy", None), ("otro", propia["history"][0]["start_at"])]
    assert "changed_by" not in propia["history"][1]  # no deja ver la cuenta de otro
    with db.connect() as c:
        assert strategies.active(c, "b")["identificacion"]["id"] == strategies.active(c)["identificacion"]["id"] == "otro"
        assert strategies.active(c, account, 2000)["identificacion"]["id"] == "otro"  # antes de elegir
    strategies.activate(db, "b", "murphy")
    strategies.activate(db, "b", "otro")
    assert api.get("/api/strategies").json() == propia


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
    assert second["end_at"] is None
    with db.connect() as c:
        assert strategies.active(c, account)["identificacion"]["id"] == "otro"
        assert strategies.active(c, account, first["start_at"])["identificacion"]["id"] == "murphy"
