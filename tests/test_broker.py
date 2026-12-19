from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

import pytest
import sqlalchemy as sa
from fastapi.testclient import TestClient

from backend.api import create_app
from backend.scenario import indicators
from backend.store import connect, initialize, sessions, snapshots, state
from backend.worker import ZONE, slot, tick

HEADERS = {"Origin": "http://localhost:8000", "X-Broker": "panel"}


def now(day, h=10, m=30):
    return datetime(2026, 12, day, h, m, tzinfo=ZONE)


@pytest.fixture
def db(tmp_path, monkeypatch):
    monkeypatch.setenv("BROKER_DEMO_DB", "sqlite:///" + str(tmp_path / "db.sqlite"))
    monkeypatch.setenv("BROKER_GOOGLE_CLIENT_ID", "client.test")
    monkeypatch.setenv("BROKER_GOOGLE_SUB", "approved")
    monkeypatch.setenv("BROKER_ORIGIN", "http://localhost:8000")
    monkeypatch.delenv("BROKER_DEMO_HOLIDAYS", raising=False)
    engine = connect()
    initialize(engine)
    yield engine
    engine.dispose()


def identity(token, client):
    assert client == "client.test"
    if token == "invalid":
        raise ValueError()
    return {"sub": token}


@pytest.fixture
def api(db):
    with TestClient(
        create_app(db, identity), base_url=HEADERS["Origin"], headers=HEADERS
    ) as c:
        yield c


def login(api):
    r = api.post("/api/auth/google", json={"credential": "approved"})
    assert r.status_code == 200
    assert "httponly" in r.headers["set-cookie"].lower()


def test_closed(api, db, monkeypatch):
    for path in ("/api/status", "/api/cut?stamp=test"):
        assert api.get(path).status_code == 401
    assert (
        api.post("/api/control", json={"paused": False, "revision": 0}).status_code
        == 401
    )
    for who, status in [("invalid", 401), ("wrong", 403)]:
        assert (
            api.post("/api/auth/google", json={"credential": who}).status_code == status
        )
    assert api.get("/api/status").status_code == 401
    monkeypatch.delenv("BROKER_GOOGLE_SUB")
    client = TestClient(create_app(db, identity), headers=HEADERS)
    assert (
        client.post("/api/auth/google", json={"credential": "approved"}).status_code
        == 503
    )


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
    assert not tick(db, now(21))
    login(api)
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
    assert tick(db, now(21))
    login(api)
    assert (
        api.post("/api/control", json={"paused": True, "revision": 1}).status_code
        == 200
    )
    initialize(db)
    assert not tick(db, now(22))
    assert api.get("/api/status").json()["paused"]


def test_calendar(monkeypatch):
    assert slot(now(19)) is None
    assert slot(now(20)) is None
    assert slot(now(21, 10, 29)) is None
    assert slot(now(21, 16, 30)) is None
    assert slot(now(21, 10, 39)) == "2026-12-21 10:30"
    monkeypatch.setenv("BROKER_DEMO_HOLIDAYS", "2026-12-21")
    assert slot(now(21)) is None


def test_same_cut(db):
    with db.begin() as c:
        c.execute(state.update().values(paused=False))
    with ThreadPoolExecutor(4) as pool:
        assert sum(pool.map(lambda _: tick(db, now(21)), range(4))) == 1
    assert tick(db, now(21, 11, 10))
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
