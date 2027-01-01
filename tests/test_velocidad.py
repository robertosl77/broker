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


def test_atrasada_suelta_la_base_entre_cortes(tmp_path, monkeypatch):
    """Decisión 264: con cortes atrasados, lo que pide la pantalla entra entre uno y otro en vez de esperar a que termine el día."""
    import threading

    from backend import settings, strategies, worker
    from backend.store import exclusive, sim_cuts, state
    engine = sa.create_engine("sqlite:///" + str(tmp_path / "b.db"), connect_args={"timeout": 2})
    store.initialize(engine)
    with engine.begin() as c:
        c.execute(accounts.insert().values(id="acc1", google_sub="acc1", email="a@example.test"))
        c.execute(state.insert().values(account_id="acc1", paused=False, revision=0))
    settings.save(engine, "acc1", "nivel4.espera_apertura_min", 0, lambda *_: True)
    monkeypatch.setattr(settings, "values", lambda c, account_id=None, _v=settings.values: {
        **_v(c, account_id), "nivel2.interprete": "mecanico", "nivel3.proponente": "mecanico"})
    real = datetime(2026, 12, 18, 9, 0, tzinfo=ZONE)
    with engine.begin() as c:
        simulation.start(c, "acc1", time(11, 0), real, day=real.date(), speed=600)
    lento, empezo = simulation.store_cut, threading.Event()

    def store_cut(*a, **k):
        empezo.set()
        threading.Event().wait(0.3)
        return lento(*a, **k)
    monkeypatch.setattr(simulation, "store_cut", store_cut)
    monkeypatch.setattr(worker, "OCUPA", 0)
    motor = threading.Thread(target=worker.tick, args=(engine, real + timedelta(minutes=5), "acc1"))  # atrasada hasta el cierre
    motor.start()
    assert empezo.wait(5)
    strategies.activate(engine, "acc1", "aziz")
    with exclusive(engine, "acc1") as (c, _):
        c.execute(state.update().values(paused=True))
    motor.join(5)
    assert not motor.is_alive()  # la pausa entró y frenó lo que faltaba
    with engine.connect() as c:
        assert strategies.active(c, "acc1")["identificacion"]["autor"] == "Andrew Aziz"
        assert c.scalar(sa.select(sa.func.max(sim_cuts.c.stamp))) < "2026-12-18 17:00"


def test_atrasada_devuelve_el_turno(db, monkeypatch):
    from backend import worker
    monkeypatch.setattr(worker, "_tanda", lambda *a: None)
    monkeypatch.setattr(worker, "CEDE", 0)
    assert worker.tick(db, None, "acc1", turno=0) is True


def _con_ia(db, monkeypatch, hora=time(10, 30), speed=900, one_day=True):
    """Una rueda acelerada con Ollama express, sin un Ollama real."""
    from backend import ollama_cliente, settings
    from backend.nivel2 import express
    from backend.store import state
    express._HECHAS.clear()
    store.initialize(db)
    monkeypatch.setattr(settings, "values", lambda c, account_id=None, _v=settings.values: {
        **_v(c, account_id), "nivel2.interprete": "ollama_express", "nivel3.proponente": "mecanico", "ollama.modelo": "m"})

    def chat(config, sistema, usuario, esquema):
        ultimo = usuario.split("último ")[1].split("\n")[0]
        return (f"ESTADO: COMPLETO\nCONFIANZA: BAJA\nPRINCIPAL: NEUTRA 18:00 {ultimo}\nALTERNATIVO: -\nINVALIDA: abajo - | arriba -\n"
                "USA: tendencia\nMOTIVO: Prueba."), {"modelo": "m", "segundos": 0, "tokens": {}}
    monkeypatch.setattr(ollama_cliente, "chat", chat)
    real = datetime(2026, 12, 18, 9, 0, tzinfo=ZONE)
    with db.begin() as c:
        c.execute(accounts.insert().values(id="acc1", google_sub="acc1", email="a@example.test"))
        c.execute(state.insert().values(account_id="acc1", paused=False, revision=0))
        simulation.start(c, "acc1", hora, real, day=real.date(), speed=speed, one_day=one_day)
    return real


def _ciclo(db, ahora):
    """Lo que hace el motor en cada vuelta: preparar con la IA y después analizar el corte."""
    from backend.nivel2.proyector import PRECALCULADAS
    from backend.worker import preparar, tick
    token = PRECALCULADAS.set(preparar(db, ahora, "acc1"))
    try:
        tick(db, ahora, "acc1")
    finally:
        PRECALCULADAS.reset(token)


def _cortes(db):
    from backend.store import sim_cuts
    with db.connect() as c:
        return [s[5:] for s in c.scalars(sa.select(sim_cuts.c.stamp).order_by(sim_cuts.c.stamp))]


def test_acelerada_con_ia_espera_cada_corte(db, monkeypatch):
    real = _con_ia(db, monkeypatch)
    for vuelta in range(1, 50):  # cada consulta tarda 20 segundos: a 1 s = 15 min serían 5 horas simuladas
        _ciclo(db, real + timedelta(seconds=20 * vuelta))
    esperados = [f"12-18 {m // 60:02d}:{m % 60:02d}" for m in range(630, 1081, 10)]
    assert _cortes(db) == esperados
    with db.connect() as c:
        run = dict(c.execute(sim_runs.select()).mappings().one())
        assert simulation.dia_terminado(c, run)  # llegó a la calibración y se detuvo


def test_el_reloj_con_ia_no_pasa_del_corte_pendiente(db, monkeypatch):
    from backend import news
    real = _con_ia(db, monkeypatch, hora=time(11, 0))
    with db.connect() as c:
        run = dict(c.execute(sim_runs.select()).mappings().one())
        assert simulation.reloj(c, run, real + timedelta(minutes=5)).strftime("%d %H:%M") == "18 11:00"  # el primero todavía no se hizo
        assert news.agenda_clock(c, "acc1", real + timedelta(minutes=5))[1].strftime("%d %H:%M") == "18 11:00"
        assert simulation.espera_de_ia(c, {**run, "speed": 1}) is None  # en tiempo real no espera
    _ciclo(db, real + timedelta(seconds=20))
    with db.connect() as c:
        run = dict(c.execute(sim_runs.select()).mappings().one())
        assert simulation.reloj(c, run, real + timedelta(hours=1)).strftime("%d %H:%M") == "18 11:10"


def test_con_ia_sigue_al_dia_siguiente_desde_la_apertura(db, monkeypatch):
    real = _con_ia(db, monkeypatch, hora=time(17, 40), one_day=False)
    for vuelta in range(1, 7):
        _ciclo(db, real + timedelta(minutes=vuelta))
    # del día anterior queda solo el cierre (decisión 131); el lunes empieza en la apertura y no saltea cortes
    assert _cortes(db) == ["12-18 18:00", "12-21 10:30", "12-21 10:40", "12-21 10:50"]


def test_el_mecanico_no_espera(db):
    store.initialize(db)
    with db.begin() as c:
        c.execute(accounts.insert().values(id="acc1", google_sub="acc1", email="a@example.test"))
        run = simulation.start(c, "acc1", time(11, 0), datetime(2026, 12, 18, 9, 0, tzinfo=ZONE), speed=900)
        assert simulation.espera_de_ia(c, run) is None


def test_login_tiene_prioridad_sin_pausar_ni_perder_cortes(tmp_path, monkeypatch):
    from backend import login_priority, settings, worker
    from backend.store import sim_cuts, state

    monkeypatch.setenv("BROKER_DEMO_DB", "sqlite:///" + str(tmp_path / "priority.db"))
    engine = store.connect()
    store.initialize(engine)
    try:
        with engine.begin() as c:
            c.execute(accounts.insert().values(id="acc1", google_sub="acc1", email="a@example.test"))
            c.execute(state.insert().values(account_id="acc1", paused=False, revision=0))
        settings.save(engine, "acc1", "nivel4.espera_apertura_min", 0, lambda *_: True)
        monkeypatch.setattr(settings, "values", lambda c, account_id=None, _v=settings.values: {
            **_v(c, account_id), "nivel2.interprete": "mecanico", "nivel3.proponente": "mecanico"})
        real = datetime(2026, 12, 18, 9, 0, tzinfo=ZONE)
        with engine.begin() as c:
            run = simulation.start(c, "acc1", time(11, 0), real, speed=600)
        later = real + timedelta(seconds=6)
        with login_priority.request(engine):
            assert worker.tick(engine, later, "acc1") is False
            with engine.connect() as c:
                assert c.scalar(sa.select(sa.func.count()).select_from(sim_cuts)) == 1
                assert c.scalar(sa.select(state.c.paused)) is False
        worker.tick(engine, later, "acc1")
        with engine.connect() as c:
            cuts = c.scalars(sa.select(sim_cuts.c.stamp).where(sim_cuts.c.run_id == run["id"]).order_by(sim_cuts.c.stamp)).all()
            assert [s[11:] for s in cuts] == ["11:00", "11:10", "11:20", "11:30", "11:40", "11:50", "12:00"]
            assert c.scalar(sa.select(state.c.paused)) is False
    finally:
        engine.dispose()
