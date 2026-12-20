"""I-040: confirmación excepcional de inicio por falta de cobertura de noticias."""

from datetime import date, timedelta

import pytest
import sqlalchemy as sa
from test_broker import login, now

from backend import news
from backend.store import (
    news_graph_versions,
    news_research_tasks,
    news_startup_confirmations,
    state,
)

SYMBOLS = news.research_universe()[1]


@pytest.fixture
def account(api, db):
    return login(api)


def resume(db, account):
    with db.begin() as c:
        c.execute(state.update().where(state.c.account_id == account).values(paused=False))


def startup(db, account, at):
    with db.connect() as c:
        return news.startup_state(c, account, at)


def cover(db, account, at, symbols=SYMBOLS):
    """Registrar investigación completada del día anterior para los ámbitos dados."""
    _, start, end = news.startup_interval(at)
    with db.begin() as c:
        if not c.scalar(sa.select(sa.func.count()).select_from(news_graph_versions)):
            c.execute(news_graph_versions.insert().values(
                account_id=account, version=1, incorporated_at=end, data={}))
        for symbol in symbols:
            c.execute(news_research_tasks.insert().values(
                account_id=account, flow="incremental", scope_kind="instrument",
                scope_key=symbol, window_start=start, window_end=end,
                status="completed", completed_at=end, graph_version=1))


def test_missing_previous_day_requires_confirmation_and_never_reports_ok(db, account):
    at = now(21, 9, 40)
    view = startup(db, account, at)
    assert view["status"] == "partial" and view["requiresConfirmation"]
    assert {m["scopeKey"] for m in view["missing"]} == set(SYMBOLS)
    assert not view["authorized"] and not view["newsGateOpen"]
    # El silencio no autoriza nada ni registra respuestas.
    with db.connect() as c:
        assert c.scalar(sa.select(sa.func.count()).select_from(news_startup_confirmations)) == 0


def test_continue_covers_only_that_day_and_that_gap(db, account):
    at = now(21, 9, 40)
    gap = startup(db, account, at)["missing"]
    view = news.startup_decision(db, account, at, "continue", gap)
    # Responder no levanta la pausa manual: las cuentas nuevas arrancan pausadas.
    assert view["authorized"] and view["manualPaused"] and not view["newsGateOpen"]
    resume(db, account)
    view = startup(db, account, at)
    assert view["newsGateOpen"] and view["decision"] == "continue"
    # La brecha sigue visible mientras no se recupere.
    assert startup(db, account, at)["missing"] == gap
    assert startup(db, account, at)["authorized"]
    # No se extiende a la jornada siguiente.
    tomorrow = at + timedelta(days=1)
    assert not startup(db, account, tomorrow)["authorized"]
    # Si la brecha cambia, la respuesta anterior ya no vale.
    cover(db, account, at, SYMBOLS[:1])
    changed = startup(db, account, at)
    assert changed["missing"] != gap and not changed["authorized"]


def test_refusal_and_stale_acknowledgement_do_not_authorize(db, account):
    at = now(21, 9, 40)
    gap = startup(db, account, at)["missing"]
    assert not news.startup_decision(db, account, at, "stop", gap)["authorized"]
    with pytest.raises(ValueError):
        news.startup_decision(db, account, at, "continue", gap[:-1])
    with pytest.raises(ValueError):
        news.startup_decision(db, account, at, "continue", None)
    assert not startup(db, account, at)["authorized"]


def test_recovery_revalidates_without_an_answer_and_keeps_manual_pause(db, account):
    at = now(21, 9, 40)
    news.startup_decision(db, account, at, "continue", startup(db, account, at)["missing"])
    with db.begin() as c:
        c.execute(state.update().where(state.c.account_id == account).values(paused=True))
    cover(db, account, at)
    view = news.startup_decision(db, account, at)
    assert view["status"] == "complete" and view["authorized"]
    assert view["manualPaused"] and not view["newsGateOpen"]  # la pausa manual se conserva
    with db.connect() as c:
        decisions = c.scalars(sa.select(news_startup_confirmations.c.decision).order_by(
            news_startup_confirmations.c.at)).all()
    assert decisions == ["continue", "recovered"]


def test_unknown_universe_requires_confirmation(db, account):
    with db.connect() as c:
        view = news.startup_coverage(c, account, None, 0, 1)
    assert view["status"] == "unknown" and view["requiresConfirmation"]


def test_startup_api_is_scoped_and_checks_the_shown_gap(api, db, account):
    shown = api.get("/api/news/startup").json()
    assert shown["requiresConfirmation"] and shown["status"] == "partial"
    assert api.get("/api/status").json()["news"]["startup"]["missing"] == shown["missing"]
    assert api.post("/api/news/startup",
                    json={"decision": "continue", "missing": []}).status_code == 409
    assert api.post("/api/news/startup",
                    json={"decision": "maybe", "missing": shown["missing"]}).status_code == 422
    ok = api.post("/api/news/startup",
                  json={"decision": "continue", "missing": shown["missing"]})
    assert ok.status_code == 200 and ok.json()["authorized"]
    other = login(api, "somebody-else")
    assert other != account
    assert not api.get("/api/news/startup").json()["authorized"]
    del api.headers["X-Broker-Account"]
    assert api.get("/api/news/startup").status_code == 409


def test_simulation_does_not_resume_or_advance_without_news_confirmation(api, db, account):
    from test_broker import seed_run

    from backend.worker import tick

    seed_run(db, account, now(21, 10, 0))
    body = {"paused": False, "revision": 0}
    refused = api.post("/api/control", json=body)
    assert refused.status_code == 409 and refused.json()["detail"] == "news-startup"
    gap = api.get("/api/news/startup").json()["missing"]
    api.post("/api/news/startup", json={"decision": "continue", "missing": gap})
    assert api.post("/api/control", json=body).status_code == 200
    # Con la compuerta cerrada el worker no avanza cortes; abierta, sí.
    assert not tick(db, now(21), account, news_gate=False)
    assert tick(db, now(21), account, news_gate=True)


def test_market_calendar_is_externalized_to_the_provider(monkeypatch):
    saturday, monday = date(2026, 12, 19), date(2026, 12, 21)
    assert not news.market_day(saturday) and news.market_day(monday)
    monkeypatch.setattr(news, "MARKET_CALENDAR", lambda day: day != monday)
    assert not news.market_day(monday) and news.market_day(date(2026, 12, 22))
