"""Decisión 303: solo adquisición gratuita, sin token IA ni operaciones."""
from datetime import timedelta
from copy import deepcopy
import sqlalchemy as sa
from backend import news, news_free, news_feeds, settings
from backend.store import (free_news_notes, free_news_requests, free_news_run_details, news_research_tasks,
                           news_graph_versions, account_settings, iol_accounts, transaction)
from test_broker import api, db, login  # noqa: F401
from test_news_free import base, clave, red, a_las, base_del_grafo, correr  # noqa: F401


def no_ai(*args, **kwargs):
    raise AssertionError("La adquisición no puede usar IA")


def test_manual_sources_work_without_gemini_and_show_actual_coverage(base, clave, red, monkeypatch):
    monkeypatch.setattr(news, "is_admin", lambda *_: True)
    monkeypatch.setattr(news, "request_model", no_ai)
    t = a_las("20:00")
    news_free.request_update(base, "acc1", t)
    news_free.request_update(base, "acc1", t)
    with base.connect() as c:
        assert news_free.manual_pending(c)
        assert news_free.public_state(c, "acc1", t)["research"] is None
        assert c.scalar(sa.select(sa.func.count()).select_from(free_news_requests)) == 3
    for f in news_free.FUENTES:
        assert news_free.correr(base, f, t, manual=True, dormir=lambda _: None) == "ok"
    with base.connect() as c:
        state = news_free.public_state(c, "acc1", t + timedelta(minutes=1))
        assert not state["schedule"]["manual"] and state["status"] == "ok"
        assert state["acquisition"]["stored"] == 3
        assert state["acquisition"]["oldest"] is not None
        assert all(s["requestedFrom"] and s["parts"] for s in state["acquisition"]["sources"])
        assert c.scalar(sa.select(sa.func.count()).select_from(news_research_tasks)) == 0
        assert c.scalar(sa.select(sa.func.count()).select_from(news_graph_versions)) == 0
    # Repeated manual clicks reuse the recent attempts; no extra requests.
    count = len(red.pedidos)
    news_free.request_update(base, "acc1", t + timedelta(minutes=1))
    for f in news_free.FUENTES:
        assert news_free.correr(base, f, t + timedelta(minutes=1), manual=True, dormir=lambda _: None) == "reused"
    assert len(red.pedidos) == count


def test_missing_gnews_does_not_block_other_sources(base, red, monkeypatch):
    monkeypatch.setattr(news, "is_admin", lambda *_: True)
    monkeypatch.setattr(news, "request_model", no_ai)
    t = a_las("21:00")
    news_free.request_update(base, "acc1", t)
    assert news_free.correr(base, "gnews", t, manual=True, dormir=lambda _: None) is None
    for f in ("ambito", "yahoo"):
        assert news_free.correr(base, f, t, manual=True, dormir=lambda _: None) == "ok"
    with base.connect() as c:
        view = news_free.public_state(c, "acc1", t)
        assert not view["acquisition"]["manual"]
        assert view["acquisition"]["sources"][0]["status"] == "disabled"
        assert view["startup"]["limitedSources"] and view["startup"]["status"] != "complete"


def test_manual_retry_respects_cooldown_and_does_not_block_other_sources(base, red, monkeypatch):
    from requests import ConnectionError
    monkeypatch.setattr(news, "is_admin", lambda *_: True)
    t = a_las("20:00")
    red.cae["yahoo"] = ConnectionError()
    news_free.request_update(base, "acc1", t)
    assert news_free.correr(base, "yahoo", t, manual=True, dormir=lambda _: None) == "error"
    assert news_free.correr(base, "ambito", t, manual=True, dormir=lambda _: None) == "ok"
    assert news_free.correr(base, "yahoo", t + timedelta(minutes=1), manual=True, dormir=lambda _: None) is None
    with base.connect() as c:
        yahoo = news_free.public_state(c, "acc1", t + timedelta(minutes=1))["acquisition"]["sources"][-1]
        assert yahoo["retryAt"] == int((t+timedelta(minutes=10)).timestamp())
    red.cae.clear()
    assert news_free.correr(base, "yahoo", t + timedelta(minutes=10), manual=True, dormir=lambda _: None) == "ok"


def test_legacy_request_migration_and_evidence_preserved(base, red, monkeypatch):
    t = a_las("12:00")
    legacy = base_del_grafo()
    with transaction(base) as c:
        news.archive_graph(c, "acc1", legacy, int(t.timestamp()*1000))
        c.execute(account_settings.insert().values(account_id="acc1",key=news.MANUAL_KEY,value=1,updated_at=1))
    news_free.migrar_solicitudes(base, t)
    with base.connect() as c:
        assert news.manual_cut(c, "acc1") is None and news_free.manual_pending(c)
        assert news.graph_at(c, "acc1", int(t.timestamp()*1000)) == legacy
    assert news_free.correr(base, "ambito", t, manual=True, dormir=lambda _: None) == "ok"
    with base.connect() as c:
        merged = news_free.en_el_grafo(c, "acc1", legacy, t + timedelta(minutes=1))
        assert merged["legacyModel"] == legacy["model"] and merged["impacts"]
        assert news.graph_at(c, "acc1", int(t.timestamp()*1000)) == legacy


def test_history_window_and_frequency_use_parameters(base, red, monkeypatch):
    monkeypatch.setattr(news, "is_admin", lambda *_: True)
    settings.save(base, "acc1", "noticias.frecuencia_incremental_min", 30, news.is_admin)
    settings.save(base, "acc1", "noticias.ventana_fuentes_dias", 15, news.is_admin)
    t = a_las("11:30")
    with base.connect() as c:
        assert 720 in news_free.horarios(c,"yahoo")
        assert len(news_free.horarios(c,"gnews")) == 1
    assert news_free.correr(base, "yahoo", t, dormir=lambda _: None) == "ok"
    with base.connect() as c:
        row = c.execute(sa.select(free_news_run_details)).mappings().one()
        assert row["requested_to"] - row["requested_from"] == 15*86400


def test_api_status_and_button_no_ia_configured(api, db, monkeypatch):
    monkeypatch.setattr(news, "is_admin", lambda *_: True)
    monkeypatch.setattr(news, "request_model", no_ai)
    login(api)
    view = api.get("/api/status").json()["news"]
    assert view["configured"] and view["research"] is None
    assert view["acquisition"]["sources"][0]["status"] == "disabled"
    assert api.post("/api/news/refresh").json()["acquisition"]["manual"]
    with db.connect() as c:
        assert news_free.manual_pending(c, "yahoo")
        assert news.manual_cut(c, c.scalar(sa.select(account_settings.c.account_id).limit(1))) is None
