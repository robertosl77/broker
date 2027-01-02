"""Aceptación I-011 del ciclo de investigación con proveedor simulado y sin cuota real."""

import json
import time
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


def test_incremental_waits_for_complete_history_and_does_not_accumulate(setup):
    db, account, provider, _ = setup
    at = now(16, 10, 0)
    for i in range(5):
        assert cycle(db, account, at + timedelta(minutes=61*i),
                     history_ms=30*DAY) == "historical"
        assert flows(db, account)["incremental"]["planned"] == 0
    assert flows(db, account)["historical"]["completed"] == 5
    assert cycle(db, account, at + timedelta(minutes=245)) == "incremental"
    assert flows(db, account)["incremental"]["planned"] == 5
    # Otra hora vence mientras continúa el mismo lote: no se acumula otra ronda.
    assert cycle(db, account, at + timedelta(minutes=306)) == "incremental"
    assert flows(db, account)["incremental"]["planned"] == 5
    assert flows(db, account)["incremental"]["completed"] == 2
    assert '"flow": "incremental"' in provider.prompts[-1]
    for i in range(3):
        assert cycle(db, account, at + timedelta(minutes=307+i)) == "incremental"
    assert cycle(db, account, at + timedelta(minutes=310)) == "incremental"
    assert flows(db, account)["incremental"]["planned"] == 10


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


def test_new_key_retries_failed_windows_right_away(setup):
    """Decisión 99: una clave nueva (otro proyecto, otra cuota) no espera la hora de reintento."""
    db, account, provider, _ = setup
    at = now(16, 10, 0)
    provider.error = NewsError("Cuota agotada", "quota")
    assert cycle(db, account, at) is None
    provider.error = None
    assert cycle(db, account, at) is None  # en espera por cuota
    with db.connect() as c:
        row = c.execute(news_connections.select()).mappings().one()
    news.save_connection(
        db, account,
        {"id": row["id"], "revision": row["revision"], "provider": "GEMINI", "model": news.MODEL},
        "other_project_key_1234567890123456",
    )
    assert cycle(db, account, at) == "historical"
    with db.connect() as c:
        done = c.execute(news_research_tasks.select().where(
            news_research_tasks.c.status == "completed")).mappings().all()
    assert len(done) == 1 and done[0]["attempts"] == 2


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


def test_weekend_and_holiday_run_inside_daily_window_only(setup, monkeypatch):
    db, account, provider, _ = setup
    monkeypatch.setattr(news, "MARKET_CALENDAR", lambda day: False)
    friday = now(18, 17, 0)
    for _ in range(5):
        assert cycle(db, account, friday, history_ms=30*DAY) == "historical"
    assert flows(db, account)["incremental"]["planned"] == 0
    saturday = now(19, 12, 0)
    for _ in range(5):
        assert news.run_due(db, account, saturday) == "incremental"
    assert flows(db, account)["incremental"]["completed"] == 5
    calls = len(provider.prompts)
    assert news.run_due(db, account, now(19, 20, 0)) is None
    assert len(provider.prompts) == calls
    assert flows(db, account)["incremental"]["planned"] == 5
    sunday = now(20, 9, 30)
    assert news.run_due(db, account, sunday) == "incremental"
    with db.connect() as c:
        windows = c.execute(sa.select(
            news_research_tasks.c.window_start, news_research_tasks.c.window_end,
        ).where(
            news_research_tasks.c.flow == "incremental",
            news_research_tasks.c.scope_key == "EDN",
        ).order_by(news_research_tasks.c.window_start)).all()
    assert len(windows) == 2
    assert windows[0][0] == int(friday.timestamp() * 1000)
    assert windows[0][1] == windows[1][0]
    assert windows[1][1] == int(sunday.timestamp() * 1000)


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


def test_agenda_never_reports_ok_without_real_coverage(setup, monkeypatch):
    db, account, provider, _ = setup
    at = datetime.now(ZONE)
    monkeypatch.setattr(news, "research_universe", lambda *args: ([], ["EDN"]))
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
    for _ in range(5):
        cycle(db, account, at, history_ms=30*DAY)
    # Con 30 minutos el incremental se habilita antes que con el valor inicial.
    assert cycle(db, account, at + timedelta(minutes=31)) == "incremental"
    with db.connect() as c:
        assert news.schedule_state(c, account, at)["incrementalMinutes"] == 30


def test_schedule_waits_for_history_then_reports_next_daily_update(setup):
    db, account, provider, _ = setup
    friday = now(18, 20, 0)
    cycle(db, account, friday, history_ms=30*DAY)
    with db.connect() as c:
        view = news.schedule_state(c, account, friday)
    assert not view["agenda"] and "completar el histórico" in view["reason"]
    assert view["nextExecution"] is None
    for _ in range(4):
        cycle(db, account, friday, history_ms=30*DAY)
    with db.connect() as c:
        view = news.schedule_state(c, account, friday)
    start = datetime.fromtimestamp(view["nextExecution"] / 1000, ZONE)
    assert start.weekday() == 5 and (start.hour, start.minute) == (9, 30)


def test_daily_hours_settings_permissions_and_midnight(setup, monkeypatch):
    db, account, provider, api = setup
    keys = ("noticias.hora_inicio_incremental", "noticias.hora_fin_incremental")
    with db.connect() as c:
        assert news.news_window(c) == (news.clock_time(9, 30), news.clock_time(18, 0))
    def save(key, value):
        return api.post("/api/settings", json={"key": key, "value": value})
    monkeypatch.setenv("BROKER_AI_ADMIN_EMAILS", "nobody@example.test")
    assert save(keys[0], "20:00").status_code == 403
    monkeypatch.setenv("BROKER_AI_ADMIN_EMAILS", "approved@example.test")
    for invalid in ("24:00", "9:00", "12:60", "", None, 900):
        assert save(keys[0], invalid).status_code == 400
    assert save(keys[0], "20:00").status_code == 200
    assert save(keys[1], "02:00").status_code == 200
    with db.connect() as c:
        start, end = news.news_window(c)
    assert news.in_agenda(now(19, 20, 0), start, end)
    assert news.in_agenda(now(20, 1, 59), start, end)
    assert not news.in_agenda(now(20, 2, 0), start, end)
    assert news.next_agenda(now(20, 2, 0), start, end) == now(20, 20, 0)
    for _ in range(5):
        assert cycle(db, account, now(19, 10, 0), history_ms=30*DAY) == "historical"
    assert news.run_due(db, account, now(19, 19, 59)) is None
    assert news.run_due(db, account, now(19, 20, 0)) == "incremental"
    assert save(keys[1], "20:00").status_code == 200
    with db.connect() as c:
        start, end = news.news_window(c)
    assert news.in_agenda(now(20, 12, 0), start, end)


def test_indicator_historical_complete_incremental_pending_or_running(setup):
    db, account, provider, api = setup
    at = now(16, 10, 0)
    for _ in range(65):
        assert cycle(db, account, at) == "historical"
    # Reproduce la situación de una base anterior: lote incremental pendiente.
    from backend.news_queue import plan_due_incremental
    from backend.store import news_platform
    import time
    next_at = at + timedelta(hours=7)
    for hour in range(1, 8):
        cut = int((at + timedelta(hours=hour)).timestamp()*1000)
        plan_due_incremental(db, account, news.research_scopes(), cut, 60*60_000, 30*DAY)
    # El estado se consulta dentro de horario, con 35 pendientes de la versión anterior.
    next_at = now(17, 10, 0)
    with db.connect() as c:
        v = news.public_state(c, account, next_at)
        assert v["research"]["flows"]["historical"]["completed"] == 65
        assert v["research"]["flows"]["incremental"]["completed"] == 0
        assert v["research"]["flows"]["incremental"]["planned"] == 35
        assert v["activity"] == {"status":"warning", "detail":"Actualización incremental pendiente."}
        assert news.news_step(c, account, next_at)["status"] == "warning"
    epoch = time.time_ns()//1_000_000
    with db.begin() as c:
        c.execute(news_research_tasks.update().where(
            news_research_tasks.c.flow=="incremental").values(status="running", claimed_at=epoch))
        c.execute(news_platform.update().values(status="running", at=epoch))
    with db.connect() as c:
        v = news.public_state(c, account, next_at)
        assert v["activity"] == {"status":"running", "detail":"Obteniendo noticias incrementales en segundo plano."}
        assert news.news_step(c, account, next_at, view=v)["status"] == "running"
    # Una tarea abandonada no se considera una consulta viva, incluso si otro
    # proceso tiene el bloqueo central.
    with db.begin() as c:
        c.execute(news_research_tasks.update().where(
            news_research_tasks.c.flow=="incremental").values(claimed_at=1))
    with db.connect() as c:
        assert news.public_state(c, account, next_at)["activity"]["status"] != "running"
    with db.begin() as c:
        c.execute(news_platform.update().values(status="ok"))
        c.execute(news_research_tasks.update().where(
            news_research_tasks.c.flow=="incremental").values(status="pending"))
    with db.connect() as c:
        assert news.public_state(c, account, now(16, 20, 0))["activity"]["status"] == "pending"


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


def test_simulated_clock_controls_incremental_but_data_cut_is_real(setup):
    """Real fuera de horario, simulación entra a las 09:30: consulta real y una sola ronda."""
    from datetime import time
    from backend.simulation import start

    db, account, provider, api = setup
    history_at = now(20, 19, 0)
    for _ in range(5):
        assert cycle(db, account, history_at, history_ms=30*DAY) == "historical"
    real = now(20, 20, 0)
    with db.begin() as c:
        start(c, account, time(9, 29), real)
    with db.connect() as c:
        view = news.public_state(c, account, real)
        assert view["schedule"]["clock"] == "simulation"
        assert not view["schedule"]["agenda"]
        assert view["schedule"]["nextExecution"] == int(now(20, 9, 30).timestamp()*1000)
    assert news.run_due(db, account, real) is None
    assert flows(db, account)["incremental"]["planned"] == 0
    cut = real + timedelta(minutes=1)
    for _ in range(5):
        assert news.run_due(db, account, cut) == "incremental"
    assert flows(db, account)["incremental"]["completed"] == 5
    assert "Fecha real 2026-12-20 20:01" in provider.prompts[-1]
    with db.connect() as c:
        windows = c.execute(sa.select(
            news_research_tasks.c.window_start, news_research_tasks.c.window_end,
        ).where(news_research_tasks.c.flow == "incremental")).all()
        assert set(windows) == {(int(history_at.timestamp()*1000), int(cut.timestamp()*1000))}
        schedule = news.schedule_state(c, account, cut)
        assert schedule["agenda"]
        assert schedule["nextExecution"] == int(now(20, 10, 30).timestamp()*1000)
    assert news.run_due(db, account, cut + timedelta(minutes=59)) is None
    assert news.run_due(db, account, cut + timedelta(minutes=60)) == "incremental"
    assert flows(db, account)["incremental"]["planned"] == 10

    # Cambiar a Real fuera de horario suspende los pendientes, sin borrarlos.
    assert api.post("/api/mode", json={"mode":"real"}).status_code == 200
    assert api.get("/api/status").json()["mode"] == "real"
    with db.connect() as c:
        assert news.schedule_state(c, account, cut)["clock"] == "real"
        assert not news.schedule_state(c, account, cut)["agenda"]
    assert news.run_due(db, account, cut + timedelta(minutes=61)) is None
    assert flows(db, account)["incremental"]["completed"] == 6


def test_simulation_outside_window_does_not_use_real_clock(setup):
    from datetime import time
    from backend.simulation import start

    db, account, provider, api = setup
    real = now(20, 11, 0)
    # Histórico independiente del horario, aun con hora simulada fuera del rango.
    with db.begin() as c:
        start(c, account, time(17, 59), real)
    for _ in range(5):
        assert cycle(db, account, real, history_ms=30*DAY) == "historical"
    due = real + timedelta(hours=1)
    assert news.run_due(db, account, due) is None
    assert flows(db, account)["incremental"]["planned"] == 0
    with db.connect() as c:
        schedule = news.schedule_state(c, account, due)
        assert not schedule["agenda"]
        assert schedule["clock"] == "simulation"
        assert schedule["nextExecution"] is None
        assert "solo el primer día" in schedule["reason"]
    # Vista real vuelve a seguir el horario real, sin una segunda cola.
    assert api.post("/api/mode", json={"mode":"real"}).status_code == 200
    assert news.run_due(db, account, due) == "incremental"
    # Si se reinicia la rueda desde la pantalla, se selecciona Simulación otra vez.
    status = api.get("/api/status").json()
    assert api.post("/api/simulation/start", json={"clock":"09:00","revision":status["revision"]}).status_code == 200
    status = api.get("/api/status").json()
    assert status["mode"] == "simulation" and status["news"]["schedule"]["clock"] == "simulation"


def test_mode_is_persisted_per_account_and_no_simulation_uses_real_clock(setup):
    db, account, provider, api = setup
    assert api.get("/api/status").json()["mode"] == "simulation"
    assert api.get("/api/status").json()["news"]["schedule"]["clock"] == "real"
    assert api.post("/api/mode", json={"mode":"oops"}).status_code == 422
    assert api.post("/api/mode", json={"mode":"real"}, headers={"X-Broker-Account":"wrong"}).status_code == 409
    assert api.post("/api/mode", json={"mode":"real"}).status_code == 200
    other = login(api, "other")
    assert other != account and api.get("/api/status").json()["mode"] == "simulation"
    assert login(api) == account
    assert api.get("/api/status").json()["mode"] == "real"


def test_worker_job_samples_real_clock_when_it_starts(setup):
    db, account, provider, _ = setup
    # El worker ya no proporciona un timestamp que pudo quedar viejo mientras preparaba un corte.
    assert news.run_due(db, account) == "historical"
    assert flows(db, account)["historical"]["completed"] == 1


def test_varias_claves_se_usan_en_orden_y_la_agotada_cede_a_la_siguiente(setup, monkeypatch):
    """Decisión 107: el dueño carga varias claves; con una sin cuota se sigue con la siguiente."""
    from backend import gemini_cliente, store
    db, account, _, _ = setup
    news.save_connection(db, account, {"id": None, "revision": None, "provider": "GEMINI", "model": news.MODEL},
                         "second_project_key_1234567890123456")
    with db.connect() as c:
        rows = news.candidates(c)
    assert [r["priority"] for r in rows] == [1, 2]
    monkeypatch.setattr(store, "connect", lambda: db)
    monkeypatch.setattr(news, "ENFRIAMIENTO", {})
    usadas = []

    def post(url, headers, json, timeout):
        usadas.append(headers["x-goog-api-key"])
        if headers["x-goog-api-key"].startswith("fake"):
            return type("R", (), {"status_code": 429, "text": "", "json": lambda self: {"error": {"details": [
                {"violations": [{"quotaId": "GenerateRequestsPerDayPerProject"}]}]}}})()
        return type("R", (), {"status_code": 200, "text": "", "json": lambda self: {
            "candidates": [{"content": {"parts": [{"text": "{\"ok\": 1}"}]}}]}})()
    salida, meta = gemini_cliente.chat({}, "s", {}, {}, post=post)
    assert salida == {"ok": 1} and meta["clave"] == 2 and "por día" in meta["cambio_de_clave"][0]
    # la primera queda en espera (en memoria, sin tocar la base): la próxima consulta va directo a la segunda
    usadas.clear()
    gemini_cliente.chat({}, "s", {}, {}, post=post)
    assert [k[:6] for k in usadas] == ["second"]
    with db.connect() as c:
        listado = news.list_connections(c)
    assert listado[0]["status"] == "quota" and listado[0]["retry_at"] > time.time() + 3000
    assert listado[1]["status"] == "pending"
    # sin ninguna clave libre: error de cuota claro
    news.cool_down(rows[1]["id"], 60, "quota", "Gemini sin cuota (429).")
    with pytest.raises(gemini_cliente.GeminiError, match="Gemini sin cuota"):
        gemini_cliente.chat({}, "s", {}, {}, post=post)
    # la búsqueda de noticias también toma la primera clave libre
    news.ENFRIAMIENTO.clear()
    assert [r["priority"] for r in news.usable(rows)] == [1, 2]


def test_cambiar_nombre_o_modelo_conserva_la_clave(setup, monkeypatch):
    """Decisión 251: una clave ya cargada recibe nombre y otro modelo sin volver a escribirla."""
    db, account, _, _ = setup
    monkeypatch.setattr(news, "ENFRIAMIENTO", {})

    def fila():
        with db.connect() as c:
            return news.list_connections(c)[0], news.candidates(c)[0]
    # las cargadas antes guardaban el nombre del proveedor: se muestran sin nombre, con el final de la clave
    with news.transaction(db) as c:
        c.execute(news.news_connections.update().values(name="Google Gemini", status="quota", retry_at=9_999_999_999))
    vista, antes = fila()
    clave = news.cipher().decrypt(antes["secret"].encode()).decode()
    assert vista["name"] == "" and vista["ending"] == clave[-4:] and clave not in str(vista)
    datos = {"id": vista["id"], "revision": vista["revision"], "provider": "GEMINI", "model": vista["model"]}
    # solo el nombre: también con una búsqueda en curso, y sigue en espera por cuota
    with news.transaction(db) as c:
        previo = dict(news.platform(c))
        c.execute(news.news_platform.update().values(status="running", at=time.time_ns() // 1_000_000))
    news.save_connection(db, account, dict(datos, name="  Proyecto   Uno "), "")
    vista, fila_db = fila()
    assert vista["name"] == "Proyecto Uno" and vista["status"] == "quota" and fila_db["secret"] == antes["secret"]
    with pytest.raises(news.NewsBusy):
        news.save_connection(db, account, dict(datos, model="gemini-2.5-flash-lite"), "")
    with news.transaction(db) as c:
        c.execute(news.news_platform.update().values(status=previo["status"], at=previo["at"]))
    # otro modelo: misma clave y mismo nombre; vuelve a estar disponible
    news.save_connection(db, account, dict(datos, model="gemini-2.5-flash-lite"), "")
    vista, fila_db = fila()
    assert (vista["name"], vista["model"], vista["retry_at"]) == ("Proyecto Uno", "gemini-2.5-flash-lite", 0)
    assert fila_db["secret"] == antes["secret"]


def test_modelo_sin_acceso_se_explica(monkeypatch):
    from backend import news_providers
    monkeypatch.setattr(news_providers.requests, "post", lambda *a, **k: type("R", (), {"status_code": 404})())
    with pytest.raises(NewsError) as e:
        news_providers.request_model("k", "p", True, "GEMINI", "gemini-2.5-flash-lite")
    assert e.value.code == "model" and "no tiene acceso" in str(e.value)
