"""Prueba opcional del panel compilado en un servidor aislado de loopback."""

import os
import socket
import threading
import time
from pathlib import Path

import pytest
import uvicorn

from backend.api import create_app
from backend.store import connect, initialize


def test_panel(tmp_path, monkeypatch):
    playwright = pytest.importorskip("playwright.sync_api")
    assert Path("frontend/dist/index.html").is_file(), "Primero compilar el frontend"
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        origin = f"http://127.0.0.1:{sock.getsockname()[1]}"
        monkeypatch.setenv("BROKER_DEMO_DB", "sqlite:///" + str(tmp_path / "panel.db"))
        monkeypatch.setenv("BROKER_GOOGLE_CLIENT_ID", "example.test")
        monkeypatch.setenv("BROKER_GOOGLE_SUB", "test")
        monkeypatch.setenv("BROKER_ORIGIN", origin)
        db = connect()
        initialize(db)
        app = create_app(db, lambda *_: {"sub": "test"})
        server = uvicorn.Server(uvicorn.Config(app, log_level="error", ws="none"))
        thread = threading.Thread(
            target=server.run, kwargs={"sockets": [sock]}, daemon=True
        )
        thread.start()
        try:
            for _ in range(100):
                if server.started:
                    break
                time.sleep(0.05)
            assert server.started
            with playwright.sync_playwright() as p:
                browser = p.chromium.launch(executable_path=os.getenv("CHROMIUM_BIN"))
                for width in [1150, 390, 320]:
                    page = browser.new_page(viewport={"width": width, "height": 900})
                    errors = []
                    page.on(
                        "pageerror", lambda error, target=errors: target.append(error)
                    )
                    page.route(
                        "https://accounts.google.com/**",
                        lambda route: route.fulfill(
                            content_type="application/javascript",
                            body="""window.google={accounts:{id:{
                        initialize(o){window.mock=o},
                        renderButton(el){el.innerHTML="<button>Ingreso de prueba</button>";
                        el.onclick=()=>mock.callback({credential:"test"})}
                        }}}""",
                        ),
                    )
                    page.goto(origin)
                    page.get_by_text("Ingreso de prueba").click()
                    page.get_by_text("Decisiones del día").wait_for()
                    assert page.evaluate("document.body.scrollWidth") <= width
                    assert page.locator(".marker").count() == 3
                    page.locator(".marker").first.click()
                    page.get_by_text("Anual", exact=True).click()
                    assert page.locator(".marker").count() == 0
                    page.get_by_text("Órdenes", exact=True).click()
                    page.get_by_text("Pendientes", exact=True).click()
                    assert page.locator(".event").count() == 2
                    page.locator(".event").last.click()
                    page.locator("select").select_option(index=1)
                    page.get_by_text("Histórico", exact=False).first.wait_for()
                    page.on("dialog", lambda dialog: dialog.accept())
                    before = page.locator("button.status").inner_text()
                    page.locator("button.status").click()
                    page.get_by_text(
                        "Pausar Broker"
                        if before.startswith("Reanudar")
                        else "Reanudar Broker",
                        exact=True,
                    ).wait_for()
                    page.get_by_text("Cerrar sesión").click()
                    page.get_by_text("Ingreso de prueba").wait_for()
                    assert not errors
                    page.close()
                browser.close()
        finally:
            server.should_exit = True
            thread.join(timeout=5)
            db.dispose()


def test_enrollment_panel(tmp_path, monkeypatch):
    playwright = pytest.importorskip("playwright.sync_api")
    client_id = "123-test.apps.googleusercontent.com"
    email = "owner@example.test"
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        origin = f"http://127.0.0.1:{sock.getsockname()[1]}"
        monkeypatch.setenv("BROKER_DEMO_DB", "sqlite:///" + str(tmp_path / "setup.db"))
        monkeypatch.setenv("BROKER_GOOGLE_CLIENT_ID", "")
        monkeypatch.setenv("BROKER_GOOGLE_SUB", "")
        monkeypatch.setenv("BROKER_ORIGIN", origin)
        db = connect()
        initialize(db)

        def verifier(token, audience):
            assert audience == client_id
            return {
                "sub": "owner",
                "nonce": token,
                "email": email,
                "email_verified": True,
            }

        app = create_app(db, verifier, setup_code="local-test-code")
        server = uvicorn.Server(uvicorn.Config(app, log_level="error", ws="none"))
        thread = threading.Thread(
            target=server.run, kwargs={"sockets": [sock]}, daemon=True
        )
        thread.start()
        try:
            for _ in range(100):
                if server.started:
                    break
                time.sleep(0.05)
            assert server.started
            with playwright.sync_playwright() as p:
                browser = p.chromium.launch(executable_path=os.getenv("CHROMIUM_BIN"))
                page = browser.new_page(viewport={"width": 390, "height": 900})
                errors = []
                page.on("pageerror", lambda error: errors.append(error))
                page.route(
                    "https://accounts.google.com/**",
                    lambda route: route.fulfill(
                        content_type="application/javascript",
                        body="""window.google={accounts:{id:{
                    initialize(o){window.mock=o},
                    renderButton(el){el.innerHTML="<button>Ingreso de prueba</button>";
                    el.onclick=()=>mock.callback({credential:mock.nonce||"login"})}
                    }}}""",
                    ),
                )
                page.goto(origin)
                page.get_by_label("Client ID web").fill(client_id)
                page.get_by_label("Correo del titular").fill(email)
                page.get_by_label("Código de alta de la consola").fill(
                    "local-test-code"
                )
                page.get_by_role("button", name="Vincular cuenta").click()
                page.get_by_text("Ingreso de prueba").click()
                page.get_by_text("Titular registrado.", exact=False).wait_for()
                page.get_by_text("Ingreso de prueba").click()
                page.get_by_text("Decisiones del día").wait_for()
                assert not errors
                assert page.evaluate("document.body.scrollWidth") <= 390
                page.get_by_text("Cerrar sesión").click()
                page.get_by_text("Ingreso de prueba").wait_for()
                assert page.get_by_text("Configurá tu acceso").count() == 0
                browser.close()
        finally:
            server.should_exit = True
            thread.join(timeout=5)
            db.dispose()
