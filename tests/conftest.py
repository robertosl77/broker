"""Fixtures compartidas: base temporal y cliente autenticado definidos en test_broker, y el motor fijo de las pruebas."""

import motor_prueba
import pytest
from test_broker import api, db  # noqa: F401

from backend import settings
from backend.nivel2 import interprete, proyector
from backend.nivel3 import decisor, proponente

MOTORES = ("nivel2.interprete", "nivel3.proponente")
DE_FABRICA = {k: settings.BY_KEY[k] for k in MOTORES}  # lo que trae Broker, sin el motor de las pruebas


@pytest.fixture(autouse=True)
def motor_fijo(monkeypatch):
    """Las pruebas que no eligen motor usan uno fijo, que Broker no ofrece."""
    monkeypatch.setitem(interprete.INTERPRETES, "prueba", (motor_prueba.interpretar, "1"))
    monkeypatch.setitem(proponente.PROPONENTES, "prueba", (motor_prueba.proponer, "2"))
    monkeypatch.setattr(proyector, "INTERPRETE_ACTIVO", "prueba")
    monkeypatch.setattr(decisor, "PROPONENTE_ACTIVO", "prueba")
    con_prueba = {k: (*d[:3], d[3] + "|prueba", "prueba", d[5]) for k, d in DE_FABRICA.items()}
    monkeypatch.setattr(settings, "DEFINITIONS", [con_prueba.get(d[0], d) for d in settings.DEFINITIONS])
    for k, d in con_prueba.items():
        monkeypatch.setitem(settings.BY_KEY, k, d)


@pytest.fixture
def cada_10(monkeypatch):
    """Sin la frecuencia propia de cada autor (decisión 261): para lo que se prueba con un análisis cada 10 minutos."""
    from backend import ritmo
    monkeypatch.setattr(ritmo, "del_autor", lambda _: {"decidir_min": 10})


@pytest.fixture(autouse=True)
def sin_esperar_noticias(monkeypatch):
    """Las pruebas no corren el hilo que busca noticias: el reloj acelerado no tiene a quién esperar (decisión 263)."""
    from backend import news_free
    monkeypatch.setattr(news_free, "espera", lambda *_: None)


MINIMO_UNICO = {"nivel3.ganancia_minima_operacion": 5000, "nivel3.ganancia_minima_otro_dia": None}


@pytest.fixture
def minimo_unico(monkeypatch):
    """Una sola ganancia mínima, de $ 50, sin la propia de lo comprado otro día (decisión 284): para lo que se prueba con posiciones chicas."""
    monkeypatch.setattr(settings, "DEFINITIONS", [(*d[:4], MINIMO_UNICO.get(d[0], d[4]), d[5]) for d in settings.DEFINITIONS])
