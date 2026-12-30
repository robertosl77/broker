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
        monkeypatch.setenv(
            "BROKER_GOOGLE_CLIENT_ID", "123-test.apps.googleusercontent.com"
        )
        monkeypatch.setenv("BROKER_ORIGIN", origin)
        db = connect()
        initialize(db)
        # Una cuenta por ancho: la simulación que inicia una no cambia lo que ve la siguiente.
        cuenta = {"width": 0}
        app = create_app(
            db,
            lambda *_: {
                "sub": f"test-{cuenta['width']}",
                "email": f"test-{cuenta['width']}@example.test",
                "email_verified": True,
            },
        )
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
                    cuenta["width"] = width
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
                    page.get_by_role("button", name="Jornada", exact=True).wait_for()
                    page.locator(".marker").first.wait_for()
                    assert page.evaluate("document.body.scrollWidth") <= width
                    assert page.locator(".marker").count() == 3
                    page.locator(".marker").first.click()
                    page.get_by_text("Anual", exact=True).click()
                    assert page.locator(".marker").count() == 0
                    page.get_by_text("Órdenes", exact=True).click()
                    page.get_by_text("Pendientes", exact=True).click()
                    assert page.locator(".event").count() == 2
                    page.locator(".event").last.click()
                    # El selector de cortes se eliminó (decisión 47): el gráfico completo
                    # muestra una línea por corte y al tocarla se abre su evidencia.
                    assert page.locator('select[aria-label="Consultar corte"]').count() == 0
                    page.get_by_text("Jornada", exact=True).first.click()
                    page.get_by_role("button", name="Intradiaria", exact=True).click()
                    assert page.locator(".cut-line").count() >= 1
                    page.locator(".cut-line").first.dispatch_event("click")
                    page.get_by_role("region", name="Corte de las", exact=False).get_by_text(
                        "según Murphy", exact=False
                    ).wait_for()
                    native_dialogs = []
                    page.on(
                        "dialog",
                        lambda dialog, target=native_dialogs: (
                            target.append(dialog.type),
                            dialog.dismiss(),
                        ),
                    )
                    assert page.locator(".broker-control").count() == 1
                    assert (
                        page.locator(".broker-control").get_attribute("aria-expanded")
                        is None
                    )
                    if (
                        page.locator(".broker-control").get_attribute("data-state")
                        == "paused"
                    ):
                        page.locator("button.status").click()
                        page.get_by_role(
                            "button", name="Pausar Broker", exact=True
                        ).wait_for()
                    page.locator("button.status").click()
                    modal = page.get_by_role("dialog", name="Pausar Broker")
                    modal.wait_for()
                    assert modal.get_by_role("button", name="Cancelar").evaluate(
                        "el => el === document.activeElement"
                    )
                    assert page.evaluate("document.body.scrollWidth") <= width
                    modal.get_by_role("button", name="Cancelar").click()
                    modal.wait_for(state="hidden")
                    page.get_by_role(
                        "button", name="Pausar Broker", exact=True
                    ).wait_for()
                    page.locator("button.status").click()
                    modal.wait_for()
                    page.keyboard.press("Escape")
                    modal.wait_for(state="hidden")
                    page.get_by_role(
                        "button", name="Pausar Broker", exact=True
                    ).wait_for()
                    page.locator("button.status").click()
                    modal.get_by_role("button", name="Confirmar pausa").click()
                    page.get_by_role(
                        "button", name="Reanudar Broker", exact=True
                    ).wait_for()
                    assert not native_dialogs
                    assert (
                        page.locator(".broker-control").get_attribute("data-state")
                        == "paused"
                    )
                    assert "En pausa" in page.locator(".broker-control").inner_text()
                    page.get_by_role("button", name="Real", exact=True).click()
                    page.get_by_role("button", name="Conectar mi cuenta").wait_for()
                    assert page.get_by_text("Saldo disponible").count() == 0
                    assert page.locator(".broker-control").count() == 0
                    page.get_by_role("button", name="Simulación", exact=True).click()
                    page.get_by_role(
                        "button", name="Hora simulada", exact=False
                    ).click()
                    page.get_by_role("button", name="Iniciar simulación").click()
                    # Arranca a la hora elegida; sin noticias queda en pausa hasta que el usuario decida.
                    page.locator(".sim-clock").get_by_text(
                        "10:30", exact=False
                    ).wait_for()
                    page.get_by_role(
                        "button", name="Línea de tiempo ", exact=False
                    ).click()
                    graph = page.get_by_role(
                        "button", name="Grafo de noticias · Pendiente"
                    )
                    graph.click()
                    page.get_by_text(
                        "IA de noticias sin configurar", exact=False
                    ).wait_for()
                    opening = page.get_by_role(
                        "button", name="Inicio de rueda · Completado", exact=True
                    )
                    opening.wait_for()
                    opening.hover()
                    # El conector atraviesa toda la distancia entre centros incluso con hover.
                    assert page.locator(".agenda-track").evaluate("""track => {
                        const items = [...track.children];
                        return items.slice(0, -1).every((li, i) => {
                            const line = getComputedStyle(li, "::after");
                            const dot = li.querySelector(".agenda-dot");
                            const nextDot = items[i+1].querySelector(".agenda-dot");
                            const bounds = li.getBoundingClientRect();
                            const start = bounds.x + parseFloat(line.left);
                            const end = start + parseFloat(line.width);
                            const center = el => {const r = el.getBoundingClientRect(); return r.x + r.width / 2;};
                            return Math.abs(start-center(dot)) < 2 && Math.abs(end-center(nextDot)) < 2
                                && Number(line.zIndex) < Number(getComputedStyle(dot).zIndex);
                        });
                    }""")
                    assert opening.locator("small").inner_text() == "10:30"
                    assert page.evaluate("document.body.scrollWidth") <= width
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
    email = "owner@gmail.com"
    from backend import news, news_providers

    monkeypatch.setenv("BROKER_AI_ADMIN_EMAILS", email)
    monkeypatch.setattr(news, "KEY_FILE", tmp_path / "test.key")
    key = "AQ.fake_test_key_for_panel_0123456789"

    class Reply:
        status_code = 200

        def json(self):
            return {
                "models": [
                    {
                        "name": "models/gemini-test",
                        "displayName": "Gemini de prueba",
                        "supportedGenerationMethods": ["generateContent"],
                    }
                ]
            }

    class Rejected:
        status_code = 400

        def json(self):
            return {"error": {"details": [{"reason": "API_KEY_INVALID"}]}}

    def get(url, **kwargs):
        return Reply() if kwargs["headers"]["x-goog-api-key"] == key else Rejected()

    monkeypatch.setattr(news_providers.requests, "get", get)

    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        origin = f"http://127.0.0.1:{sock.getsockname()[1]}"
        monkeypatch.setenv("BROKER_DEMO_DB", "sqlite:///" + str(tmp_path / "setup.db"))
        monkeypatch.setenv("BROKER_GOOGLE_CLIENT_ID", client_id)
        monkeypatch.setenv("BROKER_ORIGIN", origin)
        db = connect()
        initialize(db)

        def verifier(token, audience):
            assert audience == client_id
            return {
                "sub": "owner",
                "email": email,
                "email_verified": True,
            }

        app = create_app(db, verifier)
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
                    el.onclick=()=>mock.callback({credential:"login"})}
                    }}}""",
                    ),
                )
                page.goto(origin)
                assert page.get_by_label("Client ID web").count() == 0
                assert page.get_by_label("Correo del titular").count() == 0
                assert page.get_by_label("Código de alta de la consola").count() == 0
                page.get_by_text("Ingreso de prueba").click()
                page.locator(".marker").first.wait_for()
                assert not errors
                assert page.evaluate("document.body.scrollWidth") <= 390
                page.get_by_role(
                    "button", name="Noticias", exact=False
                ).first.click()
                page.get_by_role("button", name="Ir a Parámetros", exact=True).click()
                provider = page.locator(".ai-form select").first
                secret = page.locator(".ai-form input[type=password]")
                model = page.locator(".ai-model-field select")
                provider.wait_for()
                page.set_viewport_size({"width": 1150, "height": 850})
                assert provider.bounding_box()["width"] <= 205
                assert (
                    secret.bounding_box()["width"]
                    > provider.bounding_box()["width"] * 2
                )
                assert model.bounding_box()["width"] < 460
                page.get_by_label("Nombre", exact=True).fill("Proyecto de prueba")
                secret.fill("AQ.fake_invalid_key_for_panel_0123456789")
                page.get_by_role("button", name="Buscar modelos").click()
                page.get_by_role("alert").get_by_text(
                    "Google Gemini rechazó la API key", exact=False
                ).wait_for()
                secret.fill(key)
                page.get_by_role("button", name="Buscar modelos").click()
                model.locator("option", has_text="Gemini de prueba").wait_for(
                    state="attached"
                )
                model.select_option("gemini-test")
                for width in (390, 320):
                    page.set_viewport_size({"width": width, "height": 900})
                    assert page.evaluate("document.body.scrollWidth") <= width
                page.locator(".ai-form").get_by_role(
                    "button", name="Guardar", exact=True
                ).click()
                page.get_by_text("Gemini de prueba", exact=False).or_(
                    page.get_by_text("gemini-test")
                ).first.wait_for()
                page.get_by_text("Cerrar sesión").click()
                page.get_by_text("Ingreso de prueba").wait_for()
                assert page.get_by_text("Configurá tu acceso").count() == 0
                browser.close()
        finally:
            server.should_exit = True
            thread.join(timeout=5)
            db.dispose()
