"""Aceptación I-011 del ciclo de investigación con proveedor simulado y sin cuota real."""

import json
from datetime import datetime, timedelta

import pytest
import sqlalchemy as sa
from cryptography.fernet import Fernet
from test_broker import login, now

from backend import news
from backend.news_providers import NewsError
from backend.store import (
    events,
    news_account_state,
    news_connections,
    news_corporate_events,
    news_research_tasks,
)
from backend.worker import ZONE

DAY = 86_400_000
SYMBOLS = ["EDN", "GGAL", "YPFD", "PAMP", "AAPL"]


class Provider:
    """Sustituye al proveedor: registra consultas y devuelve respuestas controladas."""

    def __init__(self):
        self.prompts = []
        self.error = None
        self.searched = True
        self.url = "https://example.test/news"
        self.detail = "Hecho de prueba"
        self.extra = {}
        self.dates = None
        self.empty = False

    def __call__(self, key, prompt, grounded=False, provider="GEMINI", model=None):
        if self.error:
            raise self.error
        if grounded:
            self.prompts.append(prompt)
            if self.empty:
                return "Sin hechos relevantes", {"searched": self.searched}
            return "Evidencia", {
                "searched": self.searched,
                "groundingChunks": [{"web": {"uri": self.url, "title": "Fuente"}}],
                "groundingSupports": [
                    {"segment": {"text": "Evidencia"}, "groundingChunkIndices": [0]}
                ],
            }
        body = {
            "nodes": [
                {"id": "a", "label": "Hecho", "kind": "noticia",
                 "detail": self.detail, "sources": [0]},
                {"id": "b", "label": "Empresa", "kind": "empresa",
                 "detail": "Empresa de prueba", "sources": [0]},
            ],
            "edges": [{"from": "a", "to": "b", "label": "afecta", "sources": [0]}],
        }
        body.update(self.extra)
        return json.dumps(body), {}


@pytest.fixture
def setup(api, db, monkeypatch, tmp_path):
    monkeypatch.setattr(news, "KEY_FILE", tmp_path / "k.key")
    monkeypatch.setenv("BROKER_SECRETS_KEY", Fernet.generate_key().decode())
    monkeypatch.setenv("BROKER_AI_ADMIN_EMAILS", "approved@example.test")
    monkeypatch.setattr(news, "TASK_GAP_MS", 0)
    account = login(api)
    news.save_connection(
        db, account,
        dict(id=None, revision=None, provider="GEMINI", model=news.MODEL),
        "fake_test_key_12345678901234567890",
    )
    provider = Provider()
    monkeypatch.setattr(news, "request_model", provider)
    return db, account, provider, api


def flows(db, account):
    with db.connect() as c:
        return news.research_progress(c, account)["flows"]


def cycle(db, account, at, watchlist=SYMBOLS, **kw):
    return news.run_research_cycle(db, account, at, [], watchlist, [], **kw)


def test_new_account_plans_scoped_history_not_a_general_search(setup):
    db, account, provider, _ = setup
    at = now(16, 10, 0)
    assert cycle(db, account, at) == "historical"
    history = flows(db, account)["historical"]
    # 5 instrumentos x 13 ventanas mensuales cubren los 12 meses de referencia.
    assert history["planned"] == 65 and history["completed"] == 1
    assert history["percent"] == pytest.approx(100 / 65)
    assert flows(db, account)["incremental"]["planned"] == 0
    assert '"key": "EDN"' in provider.prompts[0] and '"flow": "historical"' in provider.prompts[0]
    with db.connect() as c:
        rows = c.execute(news_research_tasks.select()).mappings().all()
    assert len({(r["scope_key"], r["window_start"]) for r in rows}) == 65
    assert all(0 < r["window_end"] - r["window_start"] <= 30 * DAY for r in rows)
    # El histórico fijo del alta no se vuelve a planificar en cada ciclo.
    cycle(db, account, at + timedelta(minutes=5))
    assert flows(db, account)["historical"]["planned"] == 65


def test_history_runs_most_recent_window_first_for_every_instrument(setup):
    db, account, provider, _ = setup
    at = now(16, 10, 0)
    for i in range(5):
        assert cycle(db, account, at + timedelta(minutes=i)) == "historical"
    with db.connect() as c:
        rows = c.execute(news_research_tasks.select()).mappings().all()
    newest = max(r["window_end"] for r in rows)
    done = [r for r in rows if r["status"] == "completed"]
    # Cinco tareas: la ventana más reciente de cada instrumento, antes de retroceder.
    assert {r["scope_key"] for r in done} == set(SYMBOLS)
    assert {r["window_end"] for r in done} == {newest}
    assert flows(db, account)["historical"]["completed"] == 5
    # Con esas cinco tareas el día anterior queda cubierto y el aviso I-040 se cierra.
    with db.connect() as c:
        view = news.startup_state(c, account, at + timedelta(minutes=5))
    assert view["missing"] == [] and not view["requiresConfirmation"]


def test_current_news_do_not_wait_for_history_and_queue_is_kept(setup):
    db, account, provider, _ = setup
    at = now(16, 10, 0)
    cycle(db, account, at)
    assert cycle(db, account, at + timedelta(minutes=30)) == "historical"  # aún no vence
    assert flows(db, account)["incremental"]["planned"] == 0
    assert cycle(db, account, at + timedelta(minutes=61)) == "incremental"
    state = flows(db, account)
    assert state["incremental"]["planned"] == 5 and state["incremental"]["completed"] == 1
    assert state["historical"]["planned"] == 65 and state["historical"]["completed"] == 2
    assert '"flow": "incremental"' in provider.prompts[-1]


def test_quota_failure_leaves_gap_and_resumes_the_same_task(setup):
    db, account, provider, _ = setup
    at = now(16, 10, 0)
    provider.error = NewsError("Cuota agotada", "quota")
    assert cycle(db, account, at) is None
    state = flows(db, account)["historical"]
    assert state["failed"] == 1 and state["completed"] == 0 and state["percent"] == 0
    calls = len(provider.prompts)
    provider.error = None
    assert cycle(db, account, at) is None  # el proveedor está en espera por cuota
    assert len(provider.prompts) == calls
    with db.begin() as c:
        c.execute(news_connections.update().values(retry_at=0))
        c.execute(news_research_tasks.update().values(retry_at=0))
    assert cycle(db, account, at) == "historical"
    with db.connect() as c:
        done = c.execute(news_research_tasks.select().where(
            news_research_tasks.c.status == "completed")).mappings().all()
    assert len(done) == 1 and done[0]["attempts"] == 2
    assert flows(db, account)["historical"]["planned"] == 65


def test_valid_search_without_news_covers_window_but_failed_search_does_not(setup):
    db, account, provider, _ = setup
    at = now(16, 10, 0)
    provider.empty = True
    assert cycle(db, account, at) == "historical"
    state = flows(db, account)["historical"]
    assert state["completed"] == 1
    with db.connect() as c:
        assert news.graph(c, account) is None  # no se publica un grafo vacío
        task = c.execute(news_research_tasks.select().where(
            news_research_tasks.c.status == "completed")).mappings().one()
        assert task["graph_version"] is not None
    provider.searched = False  # sin prueba de búsqueda, no hay cobertura
    assert cycle(db, account, at) is None
    assert flows(db, account)["historical"]["completed"] == 1
    assert flows(db, account)["historical"]["failed"] == 1


def test_scope_changes_keep_knowledge_and_stop_specific_research(setup):
    db, account, provider, _ = setup
    at = now(16, 10, 0)
    cycle(db, account, at, ["EDN", "GGAL"])
    assert flows(db, account)["historical"]["planned"] == 26
    with db.connect() as c:
        before = news.graph(c, account)
    asked = len(provider.prompts)
    # Baja de EDN: no se investiga más, pero nada se borra.
    cycle(db, account, at, ["GGAL"])
    assert '"key": "GGAL"' in provider.prompts[asked]
    assert flows(db, account)["historical"]["planned"] == 26
    with db.connect() as c:
        assert news.graph(c, account)["nodes"] == before["nodes"] + [
            n for n in news.graph(c, account)["nodes"] if n not in before["nodes"]]
        assert news.graph(c, account)["nodes"]
    # Alta posterior: se reanuda el alcance faltante sin replanificarlo.
    cycle(db, account, at, ["EDN", "GGAL"])
    assert flows(db, account)["historical"]["planned"] == 26


def test_accounts_do_not_share_queue_or_graph(setup):
    db, account, provider, api = setup
    cycle(db, account, now(16, 10, 0))
    other = login(api, "somebody-else")
    assert other != account
    assert flows(db, other)["historical"]["planned"] == 0
    with db.connect() as c:
        assert news.graph(c, other) is None
        assert news.graph(c, account) is not None


def test_weekend_interval_is_recovered_on_first_business_window(setup):
    db, account, provider, _ = setup
    friday = now(18, 17, 0)
    cycle(db, account, friday, incremental_allowed=True)
    saturday = now(19, 12, 0)
    # Sábado: se planifican los intervalos pero no se ejecutan novedades.
    assert cycle(db, account, saturday, incremental_allowed=False) == "historical"
    assert flows(db, account)["incremental"]["completed"] == 0
    assert flows(db, account)["incremental"]["planned"] == 5
    monday = datetime(2026, 12, 21, 9, 35, tzinfo=ZONE)
    assert news.run_due(db, account, monday) == "incremental"
    with db.connect() as c:
        done = c.execute(news_research_tasks.select().where(
            news_research_tasks.c.flow == "incremental",
            news_research_tasks.c.status == "completed")).mappings().all()
        windows = c.execute(sa.select(
            news_research_tasks.c.window_start, news_research_tasks.c.window_end,
        ).where(
            news_research_tasks.c.flow == "incremental",
            news_research_tasks.c.scope_key == "EDN",
        ).order_by(news_research_tasks.c.window_start)).all()
    # Se retoma primero el intervalo más antiguo, que arranca en el último corte.
    assert len(done) == 1 and done[0]["window_start"] == int(friday.timestamp() * 1000)
    # Sábado y domingo quedan planificados sin huecos hasta el lunes.
    assert windows[0][0] == done[0]["window_start"]
    assert all(a[1] == b[0] for a, b in zip(windows, windows[1:], strict=False))
    assert windows[-1][1] >= int(datetime(2026, 12, 21, 9, 35, tzinfo=ZONE).timestamp() * 1000) - 1


def test_run_due_respects_provider_pacing_and_requires_configuration(setup, monkeypatch):
    db, account, provider, _ = setup
    at = now(16, 10, 0)
    monkeypatch.setattr(news, "TASK_GAP_MS", 10 * 60_000)
    assert news.run_due(db, account, at) == "historical"
    assert news.run_due(db, account, at + timedelta(minutes=1)) is None
    assert len(provider.prompts) == 1
    with db.begin() as c:
        c.execute(news_connections.delete())
    assert news.run_due(db, account, at + timedelta(minutes=30)) is None


def test_dates_validity_sources_and_corporate_candidates(setup):
    db, account, provider, _ = setup
    provider.extra = {
        "sourceDates": [{"source": 0, "publishedAt": "2026-12-10"}],
        "edges": [{"from": "a", "to": "b", "label": "afecta", "sources": [0],
                   "validFrom": "2026-12-01", "validTo": "2027-01-31",
                   "confirmation": "declaracion"}],
        "corporateEvents": [
            {"instrument": "EDN", "kind": "split", "factor": "10",
             "announcementDate": "2026-12-01", "effectiveDate": "2027-01-15",
             "sources": [0]},
            {"instrument": "EDN", "kind": "split", "factor": "abc",
             "announcementDate": "2026-12-01", "effectiveDate": "2027-01-15",
             "sources": [0]},
        ],
    }
    cycle(db, account, now(16, 10, 0))
    with db.connect() as c:
        graph = news.graph(c, account)
    assert graph["sources"][0]["publishedAt"] == "2026-12-10"
    assert graph["sources"][0]["publishedAtBasis"] == "declared"
    assert graph["edges"][0]["validTo"] == "2027-01-31"
    assert [e["verification"] for e in graph["corporateEvents"]] == ["pending"]
    # Llega al registro versionado como pendiente: ninguna serie se ajusta por ello.
    with db.connect() as c:
        rows = c.execute(news_corporate_events.select()).mappings().all()
    assert [(r["instrument"], r["status"], r["seq"]) for r in rows] == [("EDN", "pending", 1)]
    # Una fecha de publicación futura se descarta: queda desconocida.
    provider.url = "https://example.test/other"
    provider.extra = {"sourceDates": [{"source": 0, "publishedAt": "2027-06-01"}]}
    cycle(db, account, now(16, 10, 5))
    with db.connect() as c:
        graph = news.graph(c, account)
    other = next(s for s in graph["sources"] if s["url"].endswith("/other"))
    assert other["publishedAt"] is None and "publishedAtBasis" not in other


def test_repeated_fact_with_new_source_is_one_event_with_two_sources(setup):
    db, account, provider, _ = setup
    cycle(db, account, now(16, 10, 0))
    provider.url = "https://example.test/second-outlet"
    cycle(db, account, now(16, 10, 5))
    with db.connect() as c:
        graph = news.graph(c, account)
    facts = [n for n in graph["nodes"] if n["label"] == "Hecho"]
    assert len(facts) == 1 and len(facts[0]["sources"]) == 2
    with db.connect() as c:
        versions = c.scalar(sa.select(sa.func.count()).select_from(
            sa.table("broker_news_graph_versions")))
    assert versions == 2  # cada incorporación conserva su versión anterior
    with db.connect() as c:
        assert c.scalar(sa.select(news_account_state.c.status)) == "ok"


def test_restart_in_the_middle_recovers_the_task_without_duplicates(setup):
    db, account, provider, _ = setup
    at = now(16, 10, 0)
    cycle(db, account, at)
    with db.begin() as c:
        # Simula una caída: la tarea quedó asignada y nunca terminó.
        c.execute(news_research_tasks.update().where(
            news_research_tasks.c.status == "completed").values(
            status="running", claim="dead", claimed_at=1, completed_at=None,
            graph_version=None))
    assert flows(db, account)["historical"]["completed"] == 0
    assert cycle(db, account, at) == "historical"
    with db.connect() as c:
        rows = c.execute(news_research_tasks.select().where(
            news_research_tasks.c.status == "completed")).mappings().all()
    assert len(rows) == 1 and rows[0]["attempts"] == 2
    assert flows(db, account)["historical"]["planned"] == 65


def test_old_fact_is_kept_when_new_information_arrives(setup):
    db, account, provider, _ = setup
    cycle(db, account, now(16, 10, 0))
    provider.detail = "Hecho nuevo de otra jornada"
    cycle(db, account, now(16, 10, 5))
    with db.connect() as c:
        current = news.graph(c, account)
        first = c.scalar(sa.select(sa.text("data")).select_from(
            sa.table("broker_news_graph_versions")).where(sa.text("version = 1")))
    details = {n["detail"] for n in current["nodes"]}
    assert {"Hecho de prueba", "Hecho nuevo de otra jornada"} <= details
    assert {n["detail"] for n in json.loads(first)["nodes"]} >= {"Hecho de prueba"}


def test_agenda_never_reports_ok_without_real_coverage(setup):
    db, account, provider, _ = setup
    at = datetime.now(ZONE)
    with db.connect() as c:
        assert news.news_step(c, account, at)["status"] == "pending"
    provider.error = NewsError("Sin conexión", "network")
    cycle(db, account, at, ["EDN"], history_ms=30 * DAY)
    with db.connect() as c:
        step = news.news_step(c, account, at)
    assert step["status"] == "warning" and "fallida" in step["detail"]
    provider.error = None
    with db.begin() as c:
        c.execute(news_research_tasks.update().values(retry_at=0))
        c.execute(news_connections.update().values(retry_at=0))
    # Un solo ámbito con un único mes de histórico: al completarse hay cobertura real.
    assert cycle(db, account, at, ["EDN"], history_ms=30 * DAY) == "historical"
    with db.connect() as c:
        step = news.news_step(c, account, at)
    assert step["status"] == "ok" and "Cobertura planificada completa" in step["detail"]
    # El último grafo se conserva y se declara aunque una actualización posterior falle.
    assert "Último grafo real" in step["detail"]


def test_log_records_provider_window_and_cut_without_secrets(setup):
    db, account, provider, api = setup
    cycle(db, account, now(16, 10, 0))
    with db.connect() as c:
        lines = c.scalars(sa.select(events.c.text).where(
            events.c.account_id == account, events.c.source == "Noticias")).all()
    text = " ".join(lines)
    assert "[historical] instrument:EDN" in text and "GEMINI/" in text
    assert "corte 2026-12-16 10:00" in text
    assert "fake_test_key" not in text


def test_incremental_frequency_is_configurable_by_admin_only(setup, monkeypatch):
    db, account, provider, api = setup
    with db.connect() as c:
        assert news.incremental_minutes(c) == 60
    with pytest.raises(ValueError):
        news.set_incremental_minutes(db, account, 4)
    monkeypatch.setenv("BROKER_AI_ADMIN_EMAILS", "other@example.test")
    with pytest.raises(PermissionError):
        news.set_incremental_minutes(db, account, 30)
    monkeypatch.setenv("BROKER_AI_ADMIN_EMAILS", "approved@example.test")
    assert news.set_incremental_minutes(db, account, 30) == 30
    at = now(16, 10, 0)
    cycle(db, account, at)
    # Con 30 minutos el incremental se planifica antes que con el valor inicial.
    assert cycle(db, account, at + timedelta(minutes=31)) == "incremental"
    with db.connect() as c:
        assert news.schedule_state(c, account, at)["incrementalMinutes"] == 30


def test_schedule_shows_next_planning_and_next_execution(setup):
    db, account, provider, _ = setup
    friday = now(18, 20, 0)
    cycle(db, account, friday)
    with db.connect() as c:
        view = news.schedule_state(c, account, friday)
    assert not view["agenda"] and "histórica sigue avanzando" in view["reason"]
    start = datetime.fromtimestamp(view["nextExecution"] / 1000, ZONE)
    assert start.weekday() == 0 and (start.hour, start.minute) == (9, 30)
    assert view["nextPlanning"] == int(friday.timestamp() * 1000) + 60 * 60_000


def test_settings_endpoint_requires_admin_and_validates_range(setup, monkeypatch):
    db, account, provider, api = setup
    monkeypatch.setenv("BROKER_AI_ADMIN_EMAILS", "nobody@example.test")
    assert api.post("/api/news/settings", json={"incrementalMinutes": 30}).status_code == 403
    monkeypatch.setenv("BROKER_AI_ADMIN_EMAILS", "approved@example.test")
    assert api.post("/api/news/settings", json={"incrementalMinutes": 2}).status_code == 422
    assert api.post("/api/news/settings", json={"incrementalMinutes": 45}).json() == {
        "incrementalMinutes": 45}
    assert api.get("/api/status").json()["news"]["schedule"]["incrementalMinutes"] == 45


def test_graph_export_is_scoped_and_reports_completeness(setup):
    db, account, provider, api = setup
    cycle(db, account, now(16, 10, 0))
    body = api.get("/api/news/export")
    assert body.status_code == 200
    assert "attachment" in body.headers["content-disposition"]
    data = body.json()
    assert data["graph"]["nodes"] and data["quality"]["nodes"] == len(data["graph"]["nodes"])
    assert data["quality"]["percentEventDateKnown"] == 0  # el proveedor de prueba no informa fechas
    assert "fake_test_key" not in body.text
    other = login(api, "someone-else")
    api.headers["X-Broker-Account"] = other
    assert api.get("/api/news/export").json()["graph"] is None
    api.headers["X-Broker-Account"] = "otra-cuenta"
    assert api.get("/api/news/export").status_code == 409
