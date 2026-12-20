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
    monkeypatch.setenv("BROKER_GOOGLE_CLIENT_ID", "123-test.apps.googleusercontent.com")
    monkeypatch.setenv("BROKER_GOOGLE_SUB", "approved")
    monkeypatch.setenv("BROKER_GOOGLE_OWNER_EMAIL", "")
    monkeypatch.setenv("BROKER_ORIGIN", "http://localhost:8000")
    monkeypatch.delenv("BROKER_DEMO_HOLIDAYS", raising=False)
    engine = connect()
    initialize(engine)
    yield engine
    engine.dispose()


def identity(token, client):
    assert client == "123-test.apps.googleusercontent.com"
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


def test_first_login_single_click_and_restart(db, monkeypatch):
    from backend.store import google_owner

    monkeypatch.setenv("BROKER_GOOGLE_SUB", "")
    monkeypatch.setenv("BROKER_GOOGLE_OWNER_EMAIL", "owner@gmail.com")
    client_id = "123-test.apps.googleusercontent.com"

    def verifier(token, audience):
        assert audience == client_id
        if token == "invalid":
            raise ValueError()
        return {
            "sub": token,
            "email": "other@gmail.com" if token == "other" else "owner@gmail.com",
            "email_verified": token != "unverified",
        }

    with TestClient(
        create_app(db, verifier), base_url=HEADERS["Origin"], headers=HEADERS
    ) as c:
        assert c.get("/api/auth/config").json() == {"clientId": client_id}
        assert c.get("/api/status").status_code == 401
        for token, status in [("invalid", 401), ("other", 403), ("unverified", 403)]:
            assert (
                c.post("/api/auth/google", json={"credential": token}).status_code
                == status
            )
        assert (
            c.post(
                "/api/auth/google",
                json={"credential": "owner"},
                headers={"Origin": "https://foreign.invalid"},
            ).status_code
            == 403
        )
        with db.connect() as conn:
            assert (
                conn.scalar(sa.select(sa.func.count()).select_from(google_owner)) == 0
            )
        assert (
            c.post("/api/auth/google", json={"credential": "owner"}).status_code == 200
        )
        assert c.get("/api/status").status_code == 200
        assert c.post("/api/logout").status_code == 200
    initialize(db)
    with TestClient(
        create_app(db, verifier), base_url=HEADERS["Origin"], headers=HEADERS
    ) as c:
        assert (
            c.post("/api/auth/google", json={"credential": "different-sub"}).status_code
            == 403
        )
        assert (
            c.post("/api/auth/google", json={"credential": "owner"}).status_code == 200
        )
        assert c.get("/api/status").json()["paused"]
    with db.connect() as conn:
        row = conn.execute(google_owner.select()).mappings().one()
        assert row["subject"] == "owner"
        assert row["client_id"] == ""


def test_first_login_rejects_untrusted_email_and_concurrent_claim(db, monkeypatch):
    from backend.store import google_owner

    monkeypatch.setenv("BROKER_GOOGLE_SUB", "")
    monkeypatch.setenv("BROKER_GOOGLE_OWNER_EMAIL", "owner@example.test")

    def verifier(token, audience):
        return {
            "sub": token,
            "email": "owner@example.test",
            "email_verified": True,
            **({"hd": "example.test"} if token.startswith("workspace-") else {}),
        }

    app = create_app(db, verifier)

    def attempt(token):
        with TestClient(app, base_url=HEADERS["Origin"], headers=HEADERS) as c:
            return c.post("/api/auth/google", json={"credential": token}).status_code

    # A Google account with a third-party email isn't sufficient for enrollment.
    assert attempt("untrusted") == 403
    with ThreadPoolExecutor(2) as pool:
        assert sorted(pool.map(attempt, ["workspace-a", "workspace-b"])) == [200, 403]
    with db.connect() as c:
        assert c.scalar(sa.select(sa.func.count()).select_from(google_owner)) == 1


def test_missing_config_is_closed(db, monkeypatch):
    monkeypatch.setenv("BROKER_GOOGLE_SUB", "")
    monkeypatch.setenv("BROKER_GOOGLE_OWNER_EMAIL", "")
    for client_id, email in [
        ("", "owner@gmail.com"),
        ("invalid", "owner@gmail.com"),
        ("123-test.apps.googleusercontent.com", ""),
    ]:
        monkeypatch.setenv("BROKER_GOOGLE_CLIENT_ID", client_id)
        monkeypatch.setenv("BROKER_GOOGLE_OWNER_EMAIL", email)
        with TestClient(
            create_app(db, identity), base_url=HEADERS["Origin"], headers=HEADERS
        ) as c:
            assert c.get("/api/auth/config").json() == {"clientId": ""}
            assert (
                c.post("/api/auth/google", json={"credential": "approved"}).status_code
                == 503
            )
            assert c.get("/api/status").status_code == 401
            assert c.post("/api/auth/setup/start", json={}).status_code in (404, 405)
            assert c.post("/api/auth/setup/finish", json={}).status_code in (404, 405)


def test_saved_identity_uses_environment_client(db, monkeypatch):
    from backend.store import google_owner

    with db.begin() as conn:
        conn.execute(
            google_owner.insert().values(
                id=1, client_id="old.apps.googleusercontent.com", subject="approved"
            )
        )
    monkeypatch.setenv("BROKER_GOOGLE_SUB", "")
    with TestClient(
        create_app(db, identity), base_url=HEADERS["Origin"], headers=HEADERS
    ) as c:
        assert c.get("/api/auth/config").json() == {
            "clientId": "123-test.apps.googleusercontent.com"
        }
        login(c)
    monkeypatch.setenv("BROKER_GOOGLE_CLIENT_ID", "")
    with TestClient(
        create_app(db, identity), base_url=HEADERS["Origin"], headers=HEADERS
    ) as c:
        assert c.get("/api/auth/config").json() == {"clientId": ""}
        assert (
            c.post("/api/auth/google", json={"credential": "approved"}).status_code
            == 503
        )


def test_env_example_behavior(tmp_path, monkeypatch):
    from backend import config

    monkeypatch.setattr(config, "__file__", str(tmp_path / "backend" / "config.py"))
    monkeypatch.delenv("BROKER_GOOGLE_CLIENT_ID", raising=False)
    monkeypatch.setenv("BROKER_ORIGIN", "http://localhost:9000")
    (tmp_path / ".env").write_text(
        "BROKER_GOOGLE_CLIENT_ID=example.apps.googleusercontent.com\nBROKER_ORIGIN=http://localhost:8000\n"
    )
    config.load_local_env()
    import os

    assert os.environ["BROKER_GOOGLE_CLIENT_ID"] == "example.apps.googleusercontent.com"
    assert os.environ["BROKER_ORIGIN"] == "http://localhost:9000"
