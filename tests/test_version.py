"""La versión en ejecución se informa solo a sesiones autenticadas y detecta desfases."""

from test_broker import login

from backend import version


def test_version_requires_login_and_reports_running_and_disk(api):
    assert api.get("/api/version").status_code == 401
    login(api)
    info = api.get("/api/version").json()
    assert set(info) == {"running", "disk", "restartNeeded"}
    assert info["running"]["startedAt"] > 0 and info["running"]["commit"]


def test_restart_needed_only_when_the_disk_commit_changed(monkeypatch):
    other = {**version.STARTED, "commit": "aaaaaaaa"}
    monkeypatch.setitem(version._CACHE, "value", other)
    monkeypatch.setitem(version._CACHE, "at", 10**12)
    monkeypatch.setattr(version, "STARTED", {**version.STARTED, "commit": "bbbbbbbb"})
    assert version.info()["restartNeeded"] is True
    monkeypatch.setattr(version, "STARTED", other)
    assert version.info()["restartNeeded"] is False
    unknown = {**other, "commit": "desconocida"}
    monkeypatch.setattr(version, "STARTED", unknown)
    assert version.info()["restartNeeded"] is False  # sin Git no se afirma nada
