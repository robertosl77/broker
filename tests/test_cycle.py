"""El corte de la simulación ejecuta el nivel 1 de la estrategia vigente y lo deja en el log central."""

from datetime import datetime, time

import pytest

from backend import central_log as log
from backend import settings, simulation, store
from backend.store import accounts
from backend.worker import ZONE


@pytest.fixture
def acc(db):
    store.initialize(db)
    with db.begin() as c:
        c.execute(accounts.insert().values(id="acc1", google_sub="acc1", email="a@example.test"))
    # estos casos revisan el corte de las 10:30; la espera tras la apertura tiene su propio caso (decisión 79)
    settings.save(db, "acc1", "nivel4.espera_apertura_min", 0, lambda *_: True)
    return "acc1"


def test_cada_corte_ejecuta_el_nivel_1_y_deja_resultados_e_incidencias(db, acc):
    with db.begin() as c:
        simulation.start(c, acc, time(10, 30), datetime(2026, 12, 18, 13, 0, tzinfo=ZONE), day=datetime(2026, 12, 18).date())
        todo = log.query(c, acc, day="2026-12-18")
    resultados = [r for r in todo if r["kind"] == "RESULTADO" and r["technique"] == "medias_moviles"]
    assert sorted(r["symbol"] for r in resultados) == ["AAPL", "EDN", "GGAL", "PAMP", "YPFD"]
    assert all(r["result"] == "VALIDO" and r["strategy"] == "murphy" and r["strategy_version"] == "0.1.0" for r in resultados)
    assert all(r["mode"] == "simulacion" and r["cut"].startswith("2026-12-18T10:30") for r in resultados)
    # lo no desarrollado se avisa una sola vez por jornada, no por instrumento ni por corte
    faltantes = [r for r in todo if r["kind"] == "INCIDENCIA" and r["code"] == "TECNICA_NO_REGISTRADA"]
    assert sorted({r["technique"] for r in faltantes}) == ["confirmacion_volumen", "macd", "patrones_precio", "rsi", "soporte_resistencia", "tendencia"]
