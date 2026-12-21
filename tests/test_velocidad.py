"""Velocidad del reloj simulado (decisión 122)."""

from datetime import datetime, time, timedelta

import sqlalchemy as sa

from backend import simulation, store
from backend.store import accounts, sim_runs
from backend.worker import ZONE


def test_reloj_x10_avanza_diez_veces_mas_rapido(db):
    store.initialize(db)
    with db.begin() as c:
        c.execute(accounts.insert().values(id="acc1", google_sub="acc1", email="a@example.test"))
        real = datetime(2026, 12, 18, 9, 0, tzinfo=ZONE)
        run = simulation.start(c, "acc1", time(11, 0), real, day=real.date(), speed=600)
        guardada = c.execute(sim_runs.select().where(sim_runs.c.id == run["id"])).mappings().one()
    assert guardada["speed"] == 600
    assert simulation.virtual_now(guardada, real + timedelta(seconds=1)).strftime("%H:%M") == "11:10"
    assert simulation.virtual_now({**guardada, "speed": 1}, real + timedelta(minutes=1)).strftime("%H:%M") == "11:01"


def test_velocidad_no_admitida_queda_en_tiempo_real(db):
    store.initialize(db)
    with db.begin() as c:
        c.execute(accounts.insert().values(id="acc1", google_sub="acc1", email="a@example.test"))
        run = simulation.start(c, "acc1", time(11, 0), datetime(2026, 12, 18, 9, 0, tzinfo=ZONE), speed=10)
    assert run["speed"] == 1


def test_base_anterior_recibe_la_columna(tmp_path):
    engine = sa.create_engine("sqlite:///" + str(tmp_path / "vieja.db"))
    with engine.begin() as c:
        c.execute(sa.text("CREATE TABLE broker_sim_runs (id VARCHAR(32) PRIMARY KEY, account_id VARCHAR, "
                          "real_anchor BIGINT NOT NULL, virtual_anchor BIGINT NOT NULL)"))
        c.execute(sa.text("INSERT INTO broker_sim_runs VALUES ('r1', 'a', 1, 2)"))
    store.initialize(engine)
    with engine.begin() as c:
        assert c.execute(sa.text("SELECT speed FROM broker_sim_runs WHERE id='r1'")).scalar() == 1


def test_acelerada_analiza_todos_los_cortes_sin_omitir(db, monkeypatch):
    from backend import settings
    from backend.store import sim_cuts, state
    from backend.worker import acelerada, tick
    store.initialize(db)
    with db.begin() as c:
        c.execute(accounts.insert().values(id="acc1", google_sub="acc1", email="a@example.test"))
    settings.save(db, "acc1", "nivel4.espera_apertura_min", 0, lambda *_: True)
    monkeypatch.setattr(settings, "values", lambda c, account_id=None, _v=settings.values: {
        **_v(c, account_id), "nivel2.interprete": "mecanico", "nivel3.proponente": "mecanico"})
    real = datetime(2026, 12, 18, 9, 0, tzinfo=ZONE)
    with db.begin() as c:
        simulation.start(c, "acc1", time(11, 0), real, day=real.date(), speed=600)
        c.execute(state.insert().values(account_id="acc1", paused=False, revision=0))
    assert acelerada(db)
    tick(db, real + timedelta(seconds=6), "acc1")  # 11:00 + 60 minutos en un solo ciclo
    with db.begin() as c:
        cortes = c.scalars(sa.select(sim_cuts.c.stamp).order_by(sim_cuts.c.stamp)).all()
    assert [s[11:] for s in cortes] == ["11:00", "11:10", "11:20", "11:30", "11:40", "11:50", "12:00"]
