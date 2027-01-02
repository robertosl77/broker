from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, time, timedelta

import pytest
import sqlalchemy as sa
from fastapi.testclient import TestClient

from backend.api import create_app
from backend.scenario import historical, indicators
from backend.simulation import start as sim_start
from backend.simulation import virtual_now
from backend.store import (
    accounts,
    connect,
    events,
    initialize,
    sessions,
    sim_cuts,
    sim_events,
    sim_runs,
    snapshots,
    state,
)
from backend.worker import ZONE, slot, tick

HEADERS = {"Origin": "http://localhost:8000", "X-Broker": "panel"}
CLIENT = "123-test.apps.googleusercontent.com"


def now(day, h=10, m=30):
    return datetime(2026, 12, day, h, m, tzinfo=ZONE)


@pytest.fixture
def db(tmp_path, monkeypatch):
    monkeypatch.setenv("BROKER_DEMO_DB", "sqlite:///" + str(tmp_path / "db.sqlite"))
    monkeypatch.setenv("BROKER_GOOGLE_CLIENT_ID", CLIENT)
    monkeypatch.setenv("BROKER_ORIGIN", HEADERS["Origin"])
    monkeypatch.delenv("BROKER_GOOGLE_OWNER_EMAIL", raising=False)
    monkeypatch.delenv("BROKER_GOOGLE_SUB", raising=False)
    monkeypatch.delenv("BROKER_DEMO_HOLIDAYS", raising=False)
    monkeypatch.delenv("BROKER_AI_ADMIN_EMAILS", raising=False)
    engine = connect()
    initialize(engine)
    yield engine
    engine.dispose()


def identity(token, client):
    assert client == CLIENT
    if token == "invalid":
        raise ValueError()
    return {
        "sub": token,
        "email": token + "@example.test",
        "email_verified": token != "unverified",
    }


def browser(app):
    return TestClient(app, base_url=HEADERS["Origin"], headers=HEADERS)


@pytest.fixture
def api(db):
    with browser(create_app(db, identity)) as c:
        yield c


def login(api, subject="approved"):
    r = api.post("/api/auth/google", json={"credential": subject})
    assert r.status_code == 200
    assert "httponly" in r.headers["set-cookie"].lower()
    account = api.get("/api/status").json()["accountContext"]
    api.headers["X-Broker-Account"] = account
    return account


def test_closed(api, db):
    assert api.get("/api/auth/config").json() == {"clientId": CLIENT}
    for path in ("/api/status", "/api/cut?stamp=test"):
        assert api.get(path).status_code == 401
    assert (
        api.post("/api/control", json={"paused": False, "revision": 0}).status_code
        == 401
    )
    for who, status in [("invalid", 401), ("unverified", 403)]:
        assert (
            api.post("/api/auth/google", json={"credential": who}).status_code == status
        )
    assert api.get("/api/status").status_code == 401
    with db.connect() as c:
        assert c.scalar(sa.select(sa.func.count()).select_from(accounts)) == 0


def test_logout_and_expiry(api, db):
    login(api)
    token = api.cookies["broker_local"]
    assert api.post("/api/logout").status_code == 200
    api.cookies.set("broker_local", token)
    assert api.get("/api/status").status_code == 401
    api.cookies.clear()
    login(api)
    with db.begin() as c:
        c.execute(sessions.update().values(expires=0))
    assert api.get("/api/status").status_code == 401


def seed_run(db, account, real=None):
    real = real or now(19, 22, 4)
    with db.begin() as c:
        return sim_start(c, account, time(10, 0), real)


def allow_news(client):
    """Responder «Continuar» al aviso I-040 con la brecha que muestra el servidor."""
    gap = client.get("/api/news/startup").json()["missing"]
    response = client.post(
        "/api/news/startup", json={"decision": "continue", "missing": gap}
    )
    assert response.status_code == 200


def test_pause_and_resume(api, db):
    account = login(api)
    seed_run(db, account, now(21, 10, 0))
    assert not tick(db, now(21), account)
    body = {"paused": False, "revision": 0}
    assert (
        api.post(
            "/api/control", json=body, headers={"Origin": "https://other.invalid"}
        ).status_code
        == 403
    )
    # I-040: sin confirmar las noticias del día anterior la simulación no se reanuda.
    assert api.post("/api/control", json=body).status_code == 409
    allow_news(api)
    assert api.post("/api/control", json=body).status_code == 200
    assert api.post("/api/control", json=body).status_code == 409
    api.post("/api/logout")
    assert tick(db, now(21), account)
    assert login(api) == account
    assert (
        api.post("/api/control", json={"paused": True, "revision": 1}).status_code
        == 200
    )
    initialize(db)
    assert not tick(db, now(22), account)
    assert api.get("/api/status").json()["paused"]


def test_calendar(monkeypatch):
    assert slot(now(19)) is None
    assert slot(now(20)) is None
    assert slot(now(21, 10, 29)) is None
    assert slot(now(21, 18, 0)) is None
    assert slot(now(21, 10, 39)) == "2026-12-21 10:30"
    monkeypatch.setenv("BROKER_DEMO_HOLIDAYS", "2026-12-21")
    assert slot(now(21)) is None


def test_same_cut(db, api):
    account = login(api)
    seed_run(db, account, now(21, 10, 0))
    with db.begin() as c:
        c.execute(
            state.update().where(state.c.account_id == account).values(paused=False)
        )
    with ThreadPoolExecutor(4) as pool:
        assert sum(pool.map(lambda _: tick(db, now(21), account), range(4))) == 1
    assert tick(db, now(21, 11, 10), account)
    with db.connect() as c:
        assert c.scalar(sa.select(sa.func.count()).select_from(sim_cuts)) == 3


def test_history(api):
    login(api)
    stamps = api.get("/api/status").json()["stamps"]

    def cut(i):
        return api.get("/api/cut", params={"stamp": stamps[i]}).json()

    assert cut(1)["orders"][1]["fill"] is None
    assert cut(1)["reserved"] == 510000
    last = cut(0)
    assert last["orders"][1]["fill"] == "12:20"
    assert last["available"] == 12749000 and last["realized"] == 90000
    assert last["assets"][0]["lots"] == [{"id": "B", "cost": 119500}]
    assert last == cut(0)
    assert api.get("/api/cut?stamp=missing").status_code == 404


def test_indicator():
    assert indicators([1])["changes"] == [None] * 3
    assert indicators([1, 2, 3, 4, 5]) == {
        "changes": [150, None, None],
        "average": [None] * 4 + [3],
    }


def test_two_users_isolated(db, monkeypatch):
    # Valores antiguos no intervienen: el cliente Google es la única configuración.
    monkeypatch.setenv("BROKER_GOOGLE_OWNER_EMAIL", "unrelated@example.test")
    monkeypatch.setenv("BROKER_GOOGLE_SUB", "legacy")
    app = create_app(db, identity)
    with browser(app) as a, browser(app) as b:
        aid, bid = login(a, "alice"), login(b, "bob")
        assert aid != bid
        seed_run(db, aid, now(21, 10, 0))
        assert a.get("/api/status").json()["email"] == "alice@example.test"
        assert b.get("/api/status").json()["email"] == "bob@example.test"
        allow_news(a)
        assert (
            a.post("/api/control", json={"paused": False, "revision": 0}).status_code
            == 200
        )
        assert tick(db, now(21), aid)
        assert not tick(db, now(21), bid)
        a_status, b_status = a.get("/api/status").json(), b.get("/api/status").json()
        assert not a_status["paused"] and b_status["paused"]
        assert b_status["revision"] == 0
        stamp = "2026-12-21 10:30"
        assert stamp in a_status["stamps"] and stamp not in b_status["stamps"]
        assert b.get("/api/cut", params={"stamp": stamp}).status_code == 404
        assert any(e["source"] == "Simulación" for e in a_status["events"])
        assert not any(e["source"] == "Simulación" for e in b_status["events"])
        assert (
            b.post(
                "/api/control",
                json={"paused": False, "revision": 0},
                headers={"X-Broker-Account": aid},
            ).status_code
            == 409
        )
        assert (
            b.get(
                "/api/cut", params={"stamp": stamp}, headers={"X-Broker-Account": aid}
            ).status_code
            == 409
        )
        assert a.post("/api/logout").status_code == 200
        assert b.get("/api/status").status_code == 200
        assert login(a, "alice") == aid
        assert stamp in a.get("/api/status").json()["stamps"]
        assert len(b.get("/api/status").json()["stamps"]) == 3


def test_same_sub_concurrent_registration_and_email_change(db):
    def verifier(token, client):
        return {
            "sub": "stable",
            "email": token + "@example.test",
            "email_verified": True,
        }

    app = create_app(db, verifier)

    def attempt(token):
        with browser(app) as c:
            return login(c, token)

    with ThreadPoolExecutor(4) as pool:
        ids = list(pool.map(attempt, ["email-a"] * 4))
    assert len(set(ids)) == 1
    with browser(app) as c:
        assert login(c, "email-b") == ids[0]
        assert c.get("/api/status").json()["email"] == "email-b@example.test"
    with db.connect() as c:
        assert c.scalar(sa.select(sa.func.count()).select_from(accounts)) == 1
        assert c.scalar(sa.select(sa.func.count()).select_from(state)) == 1
        assert c.scalar(sa.select(sa.func.count()).select_from(snapshots)) == 3


def test_missing_config_is_closed(db, monkeypatch):
    for client in ["", "invalid"]:
        monkeypatch.setenv("BROKER_GOOGLE_CLIENT_ID", client)
        with browser(create_app(db, identity)) as c:
            assert c.get("/api/auth/config").json() == {"clientId": ""}
            assert (
                c.post("/api/auth/google", json={"credential": "approved"}).status_code
                == 503
            )
            assert c.get("/api/status").status_code == 401
            assert c.post("/api/auth/setup/start", json={}).status_code in (404, 405)


def test_legacy_migration_isolated(db):
    # Simular el esquema antiguo, con una identidad previamente registrada.
    old = sa.MetaData()
    owner = sa.Table(
        "broker_google_owner",
        old,
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("subject", sa.String),
        sa.Column("client_id", sa.String),
    )
    control = sa.Table(
        "demo_control",
        old,
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("paused", sa.Boolean),
        sa.Column("revision", sa.Integer),
    )
    cuts = sa.Table(
        "demo_cuts",
        old,
        sa.Column("stamp", sa.String, primary_key=True),
        sa.Column("data", sa.JSON),
    )
    log = sa.Table(
        "demo_events",
        old,
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("at", sa.Integer),
        sa.Column("source", sa.String),
        sa.Column("text", sa.String),
    )
    old.create_all(db)
    with db.begin() as c:
        c.execute(owner.insert().values(id=1, subject="legacy-owner", client_id="old"))
        c.execute(control.insert().values(id=1, paused=False, revision=5))
        c.execute(
            cuts.insert(),
            [{"stamp": stamp, "data": data} for stamp, data in historical()],
        )
        c.execute(cuts.insert().values(stamp="2026-12-17 10:30", data={"old": True}))
        c.execute(
            log.insert().values(
                id=1, at=1, source="Legacy", text="Solo del titular anterior"
            )
        )
    app = create_app(db, identity)
    with browser(app) as other, browser(app) as prior:
        login(other, "other")
        assert other.get("/api/status").json()["paused"]
        assert other.get("/api/cut?stamp=2026-12-17%2010:30").status_code == 404
        aid = login(prior, "legacy-owner")
        s = prior.get("/api/status").json()
        assert s["revision"] == 5 and not s["paused"]
        assert prior.get("/api/cut?stamp=2026-12-17%2010:30").json() == {"old": True}
        assert any(e["source"] == "Legacy" for e in s["events"])
        assert not any(
            e["source"] == "Legacy" for e in other.get("/api/status").json()["events"]
        )
        assert login(prior, "legacy-owner") == aid
    with db.connect() as c:
        assert (
            c.scalar(
                sa.select(sa.func.count())
                .select_from(events)
                .where(events.c.source == "Legacy")
            )
            == 1
        )
        assert c.scalar(sa.select(sa.func.count()).select_from(owner)) == 1


def test_env_example_behavior(tmp_path, monkeypatch):
    import os

    from backend import config

    monkeypatch.setattr(config, "__file__", str(tmp_path / "backend" / "config.py"))
    monkeypatch.delenv("BROKER_GOOGLE_CLIENT_ID", raising=False)
    monkeypatch.setenv("BROKER_ORIGIN", "http://localhost:9000")
    (tmp_path / ".env").write_text(
        "BROKER_GOOGLE_CLIENT_ID=example.apps.googleusercontent.com\nBROKER_ORIGIN=http://localhost:8000\n"
    )
    config.load_local_env()
    assert os.environ["BROKER_GOOGLE_CLIENT_ID"] == "example.apps.googleusercontent.com"
    assert os.environ["BROKER_ORIGIN"] == "http://localhost:9000"


def test_virtual_clock_weekend_and_progress(api, db):
    account = login(api)
    real = now(19, 22, 4)
    run = seed_run(db, account, real)
    assert virtual_now(run, real + timedelta(minutes=3)).strftime("%H:%M") == "10:03"
    current = api.get("/api/status").json()
    assert current["simulation"]["runId"] == run["id"]
    graph = current["agenda"][3]  # decisión 260: antes van las tres fuentes gratuitas
    assert graph["status"] == "pending" and graph["actual"] is None
    assert "falta su clave" in graph["detail"] and "IA" not in graph["detail"]
    assert current["news"]["graph"] is None
    assert next(p for p in current["agenda"] if p["key"] == "open")["status"] == "pending"
    first_stamp = "2026-12-19 10:00"
    first = api.get(
        "/api/cut", params={"stamp": first_stamp, "runId": run["id"]}
    ).json()
    assert all(x["preopen"] for x in first["assets"])
    allow_news(api)
    assert (
        api.post("/api/control", json={"paused": False, "revision": 0}).status_code
        == 200
    )
    assert not tick(db, real + timedelta(minutes=29), account)
    assert tick(db, real + timedelta(minutes=30), account)
    assert not tick(db, real + timedelta(minutes=39), account)
    assert tick(db, real + timedelta(minutes=40), account)
    earlier = api.get(
        "/api/cut", params={"stamp": "2026-12-19 10:30", "runId": run["id"]}
    ).json()
    later = api.get(
        "/api/cut", params={"stamp": "2026-12-19 10:40", "runId": run["id"]}
    ).json()
    assert len(earlier["assets"]) == len(later["assets"]) == 5
    for a, b in zip(earlier["assets"], later["assets"], strict=True):
        assert len(a["prices"]) == 1 and len(b["prices"]) == 3
        assert a["prices"] == b["prices"][:1]
    assert earlier["orders"] == later["orders"] == []
    with db.connect() as c:
        assert (
            c.scalar(
                sa.select(sa.func.count())
                .select_from(sim_events)
                .where(sim_events.c.phase == "cycle")
            )
            == 2
        )
    assert (
        api.post("/api/control", json={"paused": True, "revision": 1}).status_code
        == 200
    )
    assert not tick(db, real + timedelta(minutes=50), account)
    initialize(db)
    # En pausa el reloj simulado también se detiene (decisión 131): sigue desde el corte que venía.
    assert (
        api.post("/api/control", json={"paused": False, "revision": 2}).status_code
        == 200
    )
    assert tick(db, real + timedelta(minutes=60), account)
    assert api.get("/api/status").json()["stamps"][0] == "2026-12-19 10:50"


def test_start_endpoint_reset_and_access_scope(api, db):
    login(api)
    assert (
        api.post(
            "/api/simulation/start", json={"clock": "25:00", "revision": 0}
        ).status_code
        == 422
    )
    assert (
        api.post(
            "/api/simulation/start",
            json={"clock": "10:00", "revision": 0},
            headers={"X-Broker-Account": "other"},
        ).status_code
        == 409
    )
    first = api.post("/api/simulation/start", json={"clock": "10:00", "revision": 0})
    assert first.status_code == 200
    second = api.post("/api/simulation/start", json={"clock": "11:00", "revision": 1})
    assert second.status_code == 200 and first.json()["runId"] != second.json()["runId"]
    with db.connect() as c:
        assert c.scalar(sa.select(sa.func.count()).select_from(sim_runs)) == 2
        assert c.scalar(sa.select(sa.func.count()).select_from(sim_cuts)) == 2
    stamp = api.get("/api/status").json()["stamps"][0]
    assert stamp.endswith("11:00")
    assert (
        api.get(
            "/api/cut", params={"stamp": stamp, "runId": first.json()["runId"]}
        ).status_code
        == 409
    )


def test_close_and_calibration_are_not_real_executions(api, db):
    account = login(api)
    real = now(20, 22, 0)
    run = seed_run(db, account, real)
    allow_news(api)
    assert (
        api.post("/api/control", json={"paused": False, "revision": 0}).status_code
        == 200
    )
    assert tick(db, real + timedelta(hours=8), account)
    assert not tick(db, real + timedelta(hours=8, minutes=10), account)
    with db.connect() as c:
        closed = c.execute(
            sa.select(sim_events.c.status).where(
                sim_events.c.run_id == run["id"], sim_events.c.phase == "close"
            )
        ).scalar_one()
        calibration = c.execute(
            sa.select(sim_events.c.status).where(
                sim_events.c.run_id == run["id"], sim_events.c.phase == "calibration"
            )
        ).scalar_one()
        assert closed == "ok" and calibration == "ok"
        assert c.scalar(sa.select(sa.func.count()).select_from(sim_cuts)) == 2
    cut = api.get("/api/cut", params={"stamp": "2026-12-20 18:00"}).json()
    assert cut["orders"] == []
    assert len(cut["assets"][0]["prices"]) == 91


def test_single_news_provider_permissions_and_private_graph(
    api, db, monkeypatch, tmp_path
):
    from backend import news
    from backend.store import news_connections

    monkeypatch.setattr(news, "KEY_FILE", tmp_path / "private.key")
    monkeypatch.delenv("BROKER_SECRETS_KEY", raising=False)
    monkeypatch.setenv("BROKER_AI_ADMIN_EMAILS", "approved@example.test")
    secret = "fake_test_key_12345678901234567890"
    body = {"provider": "GEMINI", "model": news.MODEL, "key": secret}
    assert api.post("/api/news/connections", json=body).status_code == 401
    other = login(api, "somebody-else")
    assert api.post("/api/news/connections", json=body).status_code == 403
    assert api.post("/api/news/models", json=body).status_code == 403
    assert api.get("/api/news/connections").status_code == 403
    assert api.post("/api/news/refresh").status_code == 403
    account = login(api)
    assert api.post("/api/news/connections", json=body).status_code == 200
    # decisión 107: el dueño puede cargar otra clave (antes, I-062, solo una)
    assert api.post("/api/news/connections", json=body).status_code == 200
    with db.connect() as c:
        encrypted = c.scalars(sa.select(news_connections.c.secret)).all()
        assert len(encrypted) == 2 and all(secret not in e for e in encrypted)
    segunda = api.get("/api/news/connections").json()["connections"][1]
    assert api.post("/api/news/connections/delete", json={"id": segunda["id"], "revision": segunda["revision"]}).status_code == 200
    calls = []
    progress_seen = []
    active_account = account
    original_state = news.set_account_state

    def record_state(c, who, **values):
        original_state(c, who, **values)
        if who == active_account and values.get("detail") in news.NEWS_STAGES:
            progress_seen.append(news.public_state(c, who)["progress"])

    monkeypatch.setattr(news, "set_account_state", record_state)

    def model(key, prompt, grounded=False, provider="GEMINI", model=None):
        calls.append((provider, grounded))
        assert key == secret
        if grounded:
            return "Evidencia de prueba", {
                "groundingChunks": [
                    {
                        "web": {
                            "uri": "https://example.test/news",
                            "title": "Fuente de prueba",
                        }
                    }
                ],
                "groundingSupports": [
                    {
                        "segment": {"text": "Evidencia de prueba"},
                        "groundingChunkIndices": [0],
                    }
                ],
            }
        return (
            '{"nodes":[{"id":"a","label":"Hecho","kind":"noticia","detail":"Prueba","sources":[0]},{"id":"b","label":"Empresa","kind":"empresa","detail":"Prueba","sources":[0]}],"edges":[{"from":"a","to":"b","label":"relación","sources":[0]}]}',
            {},
        )

    monkeypatch.setattr(news, "request_model", model)
    # El botón encola; el worker ejecuta el mismo flujo incremental que la agenda.
    queued = api.post("/api/news/refresh").json()
    assert queued["schedule"]["manual"] and not calls
    from backend import news_free
    with db.connect() as c:
        assert news.manual_cut(c, account) is None
        assert news_free.manual_pending(c)
    # La investigación manual heredada aún se prueba como unidad independiente.
    news.refresh(db, account, now(19))
    with db.connect() as c:
        result = news.public_state(c, account)
        from backend import news_free
        result["graph"] = news_free.en_el_grafo(c, account, result["graph"])
    assert calls == [("GEMINI", True), ("GEMINI", False)]
    assert result["status"] == "ok" and result["graph"]["provider"] == "GEMINI"
    assert result["progress"] is None
    assert progress_seen == [
        {"completed": i, "total": 3, "stage": stage}
        for i, stage in enumerate(news.NEWS_STAGES)
    ]
    entries = api.get("/api/news/connections").json()["connections"]
    assert len(entries) == 1 and entries[0]["status"] == "ok"
    assert "secret" not in entries[0] and secret not in api.get("/api/status").text
    assert secret not in api.get("/api/news/connections").text
    login(api, "somebody-else")
    state = api.get("/api/status").json()["news"]
    assert state["configured"] and not state["canManage"] and state["graph"] is None
    news.refresh(db, other, now(19), "sim:private:570")
    assert len(calls) == 4
    assert api.get("/api/status").json()["news"]["graph"] is not None
    login(api)
    assert api.get("/api/status").json()["news"]["graph"] == result["graph"]

    def fail(*args, **kwargs):
        raise news.NewsError("Sin conexión", "network")

    monkeypatch.setattr(news, "request_model", fail)
    news.refresh(db, account, now(19))
    response = api.get("/api/status").json()["news"]
    assert response["status"] == "pending" and response["graph"] == result["graph"]
    assert response["research"] is None  # error histórico IA no es fallo de adquisición actual
    assert response["progress"] is None
    edit = {
        "id": entries[0]["id"],
        "revision": 0,
        "provider": "OPENAI",
        "model": "gpt-5-mini",
    }
    assert api.post("/api/news/connections", json=edit).status_code == 400
    edit["key"] = "another_fake_key_1234567890"
    assert api.post("/api/news/connections", json=edit).status_code == 200
    assert api.post("/api/news/connections", json=edit).status_code == 409
    assert account != other


@pytest.mark.parametrize(
    "key",
    ["fake_test_key_12345678901234567890", "AQ.fake_test_key_12345678901234567890"],
)
def test_news_model_catalog(api, monkeypatch, tmp_path, key):
    from backend import news_providers

    monkeypatch.setenv("BROKER_AI_ADMIN_EMAILS", "approved@example.test")
    login(api)
    calls = []

    class Reply:
        status_code = 200

        def json(self):
            if len(calls) == 1:
                return {
                    "models": [
                        {
                            "name": "models/gemini-current",
                            "displayName": "Gemini actual",
                            "supportedGenerationMethods": ["generateContent"],
                        },
                        {
                            "name": "models/gemini-embedding",
                            "supportedGenerationMethods": ["generateContent"],
                        },
                    ],
                    "nextPageToken": "next",
                }
            return {
                "models": [
                    {
                        "name": "models/gemini-next",
                        "supportedGenerationMethods": ["generateContent"],
                    }
                ]
            }

    def get(url, **kwargs):
        assert kwargs["headers"]["x-goog-api-key"] == key
        assert kwargs["allow_redirects"] is False
        calls.append(dict(kwargs["params"]))
        return Reply()

    monkeypatch.setattr(news_providers.requests, "get", get)
    result = api.post("/api/news/models", json={"provider": "GEMINI", "key": key})
    assert result.status_code == 200
    assert {m["id"] for m in result.json()["models"]} == {
        "gemini-current",
        "gemini-next",
    }
    assert calls[1]["pageToken"] == "next"
    assert key not in result.text
    from backend import news

    monkeypatch.setattr(news, "KEY_FILE", tmp_path / "private.key")
    saved = api.post(
        "/api/news/connections",
        json={"provider": "GEMINI", "key": key, "model": "gemini-current"},
    )
    assert saved.status_code == 200
    assert key not in saved.text
    assert (
        api.post(
            "/api/news/models", json={"provider": "GEMINI", "key": key + " bad"}
        ).status_code
        == 400
    )
    assert (
        api.post(
            "/api/news/connections",
            json={
                "provider": "GEMINI",
                "key": key + "\r\nInjected:yes",
                "model": "gemini-current",
            },
        ).status_code
        == 400
    )


def test_news_catalog_error_safe(api, monkeypatch):
    from backend import news_providers

    monkeypatch.setenv("BROKER_AI_ADMIN_EMAILS", "approved@example.test")
    login(api)
    key = "AQ.fake_secret_key_12345678901234567890"

    class Reply:
        status_code = 400

        def json(self):
            return {
                "error": {"message": key, "details": [{"reason": "API_KEY_INVALID"}]}
            }

    monkeypatch.setattr(news_providers.requests, "get", lambda *a, **k: Reply())
    result = api.post("/api/news/models", json={"provider": "GEMINI", "key": key})
    assert result.status_code == 400
    assert "rechazó la API key" in result.json()["detail"]
    assert key not in result.text


def test_news_does_not_accept_ungrounded_output(monkeypatch):
    from backend import news

    monkeypatch.setattr(news, "request_model", lambda *a, **k: ("noticias", {}))
    with pytest.raises(news.NewsError):
        news.fetch_graph("fake", now(19))


def test_provider_grounding_adapters(monkeypatch):
    from backend import news_providers as providers

    calls = []

    def post(url, headers, body):
        calls.append((url, body))
        if "openai.com" in url:
            return {
                "status": "completed",
                "output": [
                    {"type": "web_search_call", "status": "completed"},
                    {
                        "type": "message",
                        "content": [
                            {
                                "type": "output_text",
                                "text": "Hecho verificado",
                                "annotations": [
                                    {
                                        "type": "url_citation",
                                        "start_index": 0,
                                        "end_index": 16,
                                        "url": "https://example.test/a",
                                        "title": "A",
                                    }
                                ],
                            }
                        ],
                    },
                ],
            }
        return {
            "stop_reason": "end_turn",
            "content": [
                {
                    "type": "text",
                    "text": "Hecho verificado",
                    "citations": [
                        {
                            "type": "web_search_result_location",
                            "url": "https://example.test/b",
                            "title": "B",
                        }
                    ],
                }
            ],
        }

    monkeypatch.setattr(providers, "post", post)
    for name in ("OPENAI", "ANTHROPIC"):
        text, metadata = providers.request_model(
            "fake", "Noticias", grounded=True, provider=name
        )
        assert text == "Hecho verificado"
        assert metadata["groundingSupports"][0]["segment"]["text"] == text
        assert metadata["groundingChunks"][0]["web"]["uri"].startswith("https://")
    assert calls[0][1]["tools"][0]["type"] == "web_search"
    assert calls[1][1]["tools"][0]["type"] == "web_search_20250305"


def test_login_recovers_expired_session(api, db):
    account = login(api)
    old_cookie = api.cookies["broker_local"]
    with db.begin() as c:
        c.execute(sessions.update().values(expires=0))
    assert api.get("/api/status").status_code == 401
    assert login(api) == account
    assert api.cookies["broker_local"] != old_cookie
    with db.connect() as c:
        assert c.scalar(sa.select(sa.func.count()).select_from(accounts)) == 1
        assert c.scalar(sa.select(sa.func.count()).select_from(sessions)) == 1


def test_login_locked_database_is_retriable(api, db, monkeypatch):
    from backend import api as module
    from time import monotonic

    monkeypatch.setattr(module, "AUTH_DB_WAIT_MS", 60)
    # La escritura del motor queda en curso, como puede suceder al suspender la PC.
    with db.connect() as writer:
        writer.exec_driver_sql("BEGIN IMMEDIATE")
        start = monotonic()
        blocked = api.post("/api/auth/google", json={"credential": "approved"})
        assert monotonic() - start < 3
        assert blocked.status_code == 503
        assert "base de datos está ocupada" in blocked.json()["detail"]
        assert "set-cookie" not in blocked.headers
        assert api.get("/api/status").status_code == 401
        writer.rollback()
    assert login(api)
    with db.connect() as c1, db.connect() as c2:
        # La política larga del motor no se altera ni se filtra a conexiones reutilizadas.
        assert c1.exec_driver_sql("PRAGMA busy_timeout").scalar_one() == 180000
        assert c2.exec_driver_sql("PRAGMA busy_timeout").scalar_one() == 180000


def test_login_google_transport_has_bounded_timeout(db, monkeypatch):
    from backend import api as module
    from google.auth.exceptions import TransportError

    calls = []
    def transport(*args, **kwargs):
        calls.append(kwargs["timeout"])
        raise TransportError("private information must not appear")
    def verify_token(credential, request, client, **kwargs):
        assert kwargs["clock_skew_in_seconds"] == 60
        request("https://example.test/certs", method="GET")
    monkeypatch.setattr(module, "GoogleRequest", lambda: transport)
    monkeypatch.setattr(module, "verify_oauth2_token", verify_token)
    with browser(create_app(db)) as c:
        response = c.post("/api/auth/google", json={"credential": "test"})
        assert response.status_code == 503
        assert "conectarse con Google" in response.json()["detail"]
        assert "private information" not in response.text
        assert "set-cookie" not in response.headers
    assert calls == [module.AUTH_GOOGLE_TIMEOUT]


def test_login_priority_visible_across_engines_and_expires(db):
    import os
    import time
    from backend import login_priority

    other = connect()
    try:
        assert not login_priority.waiting(other)
        with login_priority.request(db):
            assert login_priority.waiting(other)
            # El comparador usa spawn, no memoria compartida con la API.
            import subprocess
            import sys
            child = subprocess.run(
                [sys.executable, "-c", "from backend import login_priority,store; db=store.connect(); assert login_priority.waiting(db); db.dispose()"],
                capture_output=True, text=True, timeout=10,
            )
            assert child.returncode == 0, child.stderr
            with pytest.raises(RuntimeError), login_priority.request(other):
                assert login_priority.waiting(db)
                raise RuntimeError("interrupted")
            assert login_priority.waiting(other)  # el segundo ingreso no retiró la señal del primero
        assert not login_priority.waiting(other)
        stale = login_priority.directory(db) / "interrupted.wait"
        stale.touch()
        old = time.time() - login_priority.MAX_AGE - 1
        os.utime(stale, (old, old))
        assert not login_priority.waiting(other)
        assert not stale.exists()
    finally:
        other.dispose()


def test_login_entra_entre_resultados_de_comparacion_acelerada(api, db, monkeypatch):
    """Mismo 503 que informó el titular, con una tanda que no cabe en el plazo de ingreso."""
    import threading
    import time
    from backend import api as module, expertos_sim
    from backend.iol import comparadas

    account = login(api)
    with db.begin() as c:
        run = sim_start(c, account, datetime.strptime("10:30", "%H:%M").time(), now(18, 9), speed=600)
        c.execute(state.update().where(state.c.account_id == account).values(paused=False))
        c.execute(sessions.update().values(expires=0))
    # Otro motor/engine, como los procesos paralelos de la comparación.
    other = connect()
    e = expertos_sim.Expertos(other, ["elder"], run["id"])
    e.sin_anotar = [(run["id"], (i,), {}) for i in range(18)]
    started, recorded, errors = threading.Event(), [], []
    def guardar(c, i):
        c.execute(state.update().where(state.c.account_id == account).values(heartbeat=i))
        started.set()
        time.sleep(.08)
        recorded.append(i)
    def publish():
        try:
            e._anotar()
        except Exception as error:
            errors.append(error)
    monkeypatch.setattr(comparadas, "guardar", guardar)
    monkeypatch.setattr(module, "AUTH_DB_WAIT_MS", 600)
    thread = threading.Thread(target=publish)
    thread.start()
    try:
        assert started.wait(5)
        response = api.post("/api/auth/google", json={"credential": "approved"})
        assert response.status_code == 200, response.text
        assert thread.is_alive()  # entró antes de que terminaran los 18 resultados
    finally:
        thread.join(10)
        other.dispose()
    assert not errors
    assert not thread.is_alive()
    assert recorded == list(range(18))
    assert e.sin_anotar == []
    with db.connect() as c:
        row = c.execute(state.select().where(state.c.account_id == account)).mappings().one()
        assert not row["paused"]
        assert c.scalar(sa.select(sim_runs.c.speed).where(sim_runs.c.id == run["id"])) == 600
    assert api.get("/api/status").json()["accountContext"] == account


def test_local_session_duration_configurable(api, db, monkeypatch):
    import time as clock
    from types import SimpleNamespace
    from backend import api as module, session_policy, settings

    now = int(clock.time())
    monkeypatch.setattr(module, "time", SimpleNamespace(time=lambda: now))
    r = api.post("/api/auth/google", json={"credential": "approved"})
    assert r.status_code == 200
    assert "Max-Age=86400" in r.headers["set-cookie"]
    assert "HttpOnly" in r.headers["set-cookie"] and "SameSite=strict" in r.headers["set-cookie"]
    account = api.get("/api/status").json()["accountContext"]
    api.headers["X-Broker-Account"] = account
    key = session_policy.KEY
    with db.connect() as c:
        assert c.scalar(sa.select(sessions.c.expires)) == now + 24 * 3600
        original = settings.values(c, account)
    # Ya transcurrió una hora: la sesión local sigue vigente.
    now += 2 * 3600
    assert api.get("/api/status").status_code == 200
    item = next(i for i in api.get("/api/settings").json()["items"] if i["key"] == key)
    assert item["value"] == 24 and item["scope"] == "usuario"
    for bad in (0, -1, 169, None, True, 1.5, "48"):
        assert api.post("/api/settings", json={"key": key, "value": bad}).status_code == 400
    r = api.post("/api/settings", json={"key": key, "value": 72})
    assert r.status_code == 200, r.text
    assert "Max-Age=259200" in r.headers["set-cookie"]
    with db.connect() as c:
        assert c.scalar(sa.select(sessions.c.expires)) == now + 72 * 3600
        assert settings.values(c, account) == original  # no entra en parámetros de estrategias
    # Consulta automática no renueva el vencimiento; al llegar al plazo se cierra.
    now += 72 * 3600 - 1
    assert api.get("/api/status").status_code == 200
    now += 1
    assert api.get("/api/status").status_code == 401
    assert api.post("/api/settings", json={"key": key, "value": 168}).status_code == 401
    # Una nueva sesión conserva la preferencia guardada.
    r = api.post("/api/auth/google", json={"credential": "approved"})
    assert r.status_code == 200
    assert "Max-Age=259200" in r.headers["set-cookie"]
    # Reducir el plazo también se aplica inmediatamente.
    r = api.post("/api/settings", json={"key": key, "value": 1})
    assert r.status_code == 200
    assert "Max-Age=3600" in r.headers["set-cookie"]
    with db.connect() as c:
        assert c.scalar(sa.select(sessions.c.expires)) == now + 3600
    raw = api.cookies["broker_local"]
    assert api.post("/api/logout").status_code == 200
    api.cookies.set("broker_local", raw)
    assert api.get("/api/status").status_code == 401


def test_session_duration_per_account_and_local_only(api, db, monkeypatch):
    from backend import session_policy

    first = login(api)
    key = session_policy.KEY
    assert api.post("/api/settings", json={"key": key, "value": 168}).status_code == 200
    # No altera otra cuenta ni permite actualizar la sesión usando su contexto.
    with browser(create_app(db, identity)) as other:
        second = login(other, "another")
        assert second != first
        item = next(i for i in other.get("/api/settings").json()["items"] if i["key"] == key)
        assert item["value"] == 24
        assert other.post("/api/settings", headers={"X-Broker-Account": first},
                          json={"key": key, "value": 1}).status_code == 409
    # La instalación HTTPS no permite el parámetro de desarrollo ni hereda su plazo.
    remote_origin = "https://broker.example.test"
    monkeypatch.setenv("BROKER_ORIGIN", remote_origin)
    with TestClient(create_app(db, identity), base_url=remote_origin,
                    headers={**HEADERS, "Origin": remote_origin}) as remote:
        r = remote.post("/api/auth/google", json={"credential": "approved"})
        assert r.status_code == 200
        assert "Max-Age=3600" in r.headers["set-cookie"]
        assert "Secure" in r.headers["set-cookie"]
        remote.headers["X-Broker-Account"] = first
        assert key not in {i["key"] for i in remote.get("/api/settings").json()["items"]}
        assert remote.post("/api/settings", json={"key": key, "value": 168}).status_code == 403
    with db.connect() as c:
        assert session_policy.hours(c, first, True) == 168
        assert session_policy.hours(c, second, True) == 24
