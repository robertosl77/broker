"""Puerto configurable del lanzador local (decisión 178)."""

import asyncio
import socket

import pytest

from backend.config import puerto_local
from scripts import comparar_motores, iniciar


def test_puerto_de_la_direccion():
    assert puerto_local() == 8000
    assert puerto_local("http://localhost:8010/") == 8010


@pytest.mark.parametrize(
    "origen",
    [
        "http://localhost",
        "http://localhost:80",
        "http://localhost:99999",
        "http://localhost:ocho",
        "http://127.0.0.1:8010",
        "https://localhost:8010",
        "http://ejemplo.com:8010",
        "http://localhost:8010/panel",
    ],
)
def test_direccion_rechazada(origen):
    with pytest.raises(ValueError, match="BROKER_ORIGIN"):
        puerto_local(origen)


def test_no_abre_si_el_puerto_esta_ocupado(monkeypatch):
    monkeypatch.setattr(iniciar.Path, "is_file", lambda _: True)
    monkeypatch.setattr(iniciar, "connect", lambda: pytest.fail("no debía abrir"))
    with socket.create_server(("127.0.0.1", 0)) as otro:
        puerto = otro.getsockname()[1]
        monkeypatch.setenv("BROKER_ORIGIN", f"http://localhost:{puerto}")
        with pytest.raises(SystemExit, match=f"{puerto} ya está en uso"):
            asyncio.run(iniciar.main())
    assert not iniciar.puerto_ocupado(puerto)


def test_comparar_motores_usa_el_puerto_de_esa_instalacion(tmp_path):
    assert comparar_motores.puerto_de_broker(tmp_path) == 8000
    (tmp_path / ".env").write_text("BROKER_ORIGIN=http://localhost:8010\n")
    assert comparar_motores.puerto_de_broker(tmp_path) == 8010
