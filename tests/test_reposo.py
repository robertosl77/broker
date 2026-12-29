"""Decisión 238: sin bolsa, sin simulación y sin nadie en la pantalla, Broker entra en reposo; y despierta solo."""

import threading
import time
from datetime import datetime, timedelta

import pytest
import sqlalchemy as sa
from test_simulacion_igual import api, db  # noqa: F401

from backend import historial, reposo, simulation
from backend.iol import repaso
from backend.store import activity, state

NOCHE = datetime(2026, 12, 29, 2, 30, tzinfo=simulation.ZONE)  # martes


@pytest.fixture(autouse=True)
def despierto():
    reposo.DESPIERTO.set()
    yield
    reposo.DESPIERTO.set()


@pytest.mark.parametrize("hora, abierta", [("2026-12-29 10:19", False), ("2026-12-29 10:20", True), ("2026-12-29 18:29", True),
                                           ("2026-12-29 18:30", False), ("2026-12-27 12:00", False)])
def test_la_rueda_cuenta_desde_antes_de_abrir_hasta_despues_del_cierre(hora, abierta):
    assert reposo.bolsa_en_marcha(datetime.strptime(hora, "%Y-%m-%d %H:%M")) is abierta


def test_descansa_de_noche_y_despierta_con_la_pantalla_o_la_bolsa(db):  # noqa: F811
    reposo.revisar(db, NOCHE)
    assert not reposo.DESPIERTO.is_set()
    with db.begin() as c:
        c.execute(activity.insert().values(account_id="a", at=int(NOCHE.timestamp())))
    reposo.revisar(db, NOCHE + timedelta(seconds=5))
    assert reposo.DESPIERTO.is_set()
    reposo.revisar(db, NOCHE + timedelta(seconds=reposo.PRESENTE))
    assert not reposo.DESPIERTO.is_set()
    reposo.revisar(db, NOCHE.replace(hour=10, minute=20))
    assert reposo.DESPIERTO.is_set()


def test_una_simulacion_en_marcha_no_descansa_y_en_pausa_si(db):  # noqa: F811
    with db.begin() as c:
        simulation.start(c, "a", NOCHE.time(), NOCHE)
        assert not reposo.toca(c, NOCHE)
        assert reposo.trabajando(c, NOCHE, "a") and not reposo.trabajando(c, NOCHE, "otra")
        c.execute(state.update().values(paused=True))
        assert reposo.toca(c, NOCHE)


def test_si_no_se_puede_saber_queda_despierto(monkeypatch, db):  # noqa: F811
    reposo.DESPIERTO.clear()
    monkeypatch.setattr(reposo, "toca", lambda *_: 1 / 0)
    reposo.revisar(db, NOCHE)
    assert reposo.DESPIERTO.is_set()


def test_dormir_se_corta_al_despertar():
    reposo.DESPIERTO.clear()
    inicio = time.monotonic()
    threading.Timer(0.1, reposo.DESPIERTO.set).start()
    reposo.dormir(5)
    assert time.monotonic() - inicio < 3


def test_solo_la_pantalla_en_uso_cuenta_como_actividad(monkeypatch, api, db):  # noqa: F811
    from test_broker import login
    login(api)
    quien = api.get("/api/status").json()["accountContext"]
    monkeypatch.setattr(reposo, "bolsa_en_marcha", lambda _: False)
    with db.begin() as c:
        c.execute(activity.delete())
        c.execute(state.update().values(paused=True))

    def anotada():
        with db.connect() as c:
            return c.scalar(sa.select(activity.c.at).where(activity.c.account_id == quien))
    r = api.get("/api/status?idle=true").json()
    assert r["working"] is False and r["restMinutes"] == 5 and anotada() is None
    api.get("/api/status")
    assert anotada()


def test_lo_que_falta_traer_no_espera_al_reposo(monkeypatch, db):  # noqa: F811
    """Con empresas por traer, el hilo sigue de a una aunque esté en reposo."""
    reposo.DESPIERTO.clear()
    hechas, listo = [], threading.Event()
    monkeypatch.setattr(historial, "PAUSA", 0.01)
    monkeypatch.setattr(historial, "pendientes", lambda *_: [] if len(hechas) == 3 else ["GGAL"])
    monkeypatch.setattr(historial, "una", lambda *_: hechas.append(1) or (len(hechas) == 3 and listo.set()) or True)
    historial.mirar(db)
    assert listo.wait(5)


def test_el_repaso_de_cierre_descansa_entre_cortes_salvo_por_abrir(monkeypatch, db):  # noqa: F811
    pedidos = []
    monkeypatch.setattr(repaso.mercado, "dias_guardados", lambda *_: ["2026-12-28"])
    monkeypatch.setattr(repaso.cuentas, "conectadas", lambda _: [{"account_id": "a"}])
    monkeypatch.setattr(repaso, "comparar", lambda *a: pedidos.append(a[3]) or {"dia": a[2]})
    for cuando in (NOCHE, NOCHE.replace(hour=10, minute=0)):
        monkeypatch.setattr(repaso, "leer", lambda *_: None)
        with db.begin() as c:
            c.execute(repaso.account_reviews.delete())
        repaso.pendientes(db, cuando)
    assert pedidos == [True, False]
