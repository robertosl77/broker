from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

import pytest
import sqlalchemy as sa
from fastapi.testclient import TestClient

from backend.api import create_app
from backend.scenario import historical, indicators
from backend.store import (
    accounts,
    connect,
    events,
    initialize,
    sessions,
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


def test_pause_and_resume(api, db):
    account = login(api)
    assert not tick(db, now(21), account)
    body = {"paused": False, "revision": 0}
    assert (
        api.post(
            "/api/control", json=body, headers={"Origin": "https://other.invalid"}
        ).status_code
        == 403
    )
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
    assert slot(now(21, 16, 30)) is None
    assert slot(now(21, 10, 39)) == "2026-12-21 10:30"
    monkeypatch.setenv("BROKER_DEMO_HOLIDAYS", "2026-12-21")
    assert slot(now(21)) is None


def test_same_cut(db, api):
    account = login(api)
    with db.begin() as c:
        c.execute(
            state.update().where(state.c.account_id == account).values(paused=False)
        )
    with ThreadPoolExecutor(4) as pool:
        assert sum(pool.map(lambda _: tick(db, now(21), account), range(4))) == 1
    assert tick(db, now(21, 11, 10), account)
    with db.connect() as c:
        assert c.scalar(sa.select(sa.func.count()).select_from(snapshots)) == 5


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
        assert a.get("/api/status").json()["email"] == "alice@example.test"
        assert b.get("/api/status").json()["email"] == "bob@example.test"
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
        assert any(e["source"] == "Nivel 4" for e in a_status["events"])
        assert not any(e["source"] == "Nivel 4" for e in b_status["events"])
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
