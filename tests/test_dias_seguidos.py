"""La simulación sigue día tras día (decisión 131): reloj, precios que continúan, lotes que pasan de día, pausa y limpieza."""

from datetime import date, datetime, time, timedelta

import pytest
import sqlalchemy as sa
from test_news_cycle import setup as news_setup  # noqa: F401

from backend import central_log, scenario, settings, simulation, store
from backend.store import accounts, sim_cuts, sim_events, sim_lots, sim_runs, state
from backend.worker import ZONE, tick

LUNES = datetime(2026, 12, 21, 9, 0, tzinfo=ZONE)


@pytest.fixture
def rueda(db, monkeypatch):
    store.initialize(db)
    monkeypatch.setattr(settings, "values", lambda c, account_id=None, _v=settings.values: {
        **_v(c, account_id), "nivel2.interprete": "mecanico", "nivel3.proponente": "mecanico"})
    # media hora por segundo ya no se ofrece (decisión 157), pero las simulaciones que la tenían la conservan
    monkeypatch.setattr(simulation, "VELOCIDADES", (*simulation.VELOCIDADES, 1800))
    with db.begin() as c:
        c.execute(accounts.insert().values(id="acc1", google_sub="acc1", email="a@example.test"))
        c.execute(state.insert().values(account_id="acc1", paused=False, revision=0))

    def iniciar(hora=time(10, 30), speed=1800, curve=30, **k):
        with db.begin() as c:
            return simulation.start(c, "acc1", hora, LUNES, day=LUNES.date(), speed=speed, curve=curve, **k)
    return iniciar


def cortes(db):
    with db.connect() as c:
        return c.scalars(sa.select(sim_cuts.c.stamp).order_by(sim_cuts.c.stamp)).all()


def actual(c):
    return dict(c.execute(sim_runs.select()).mappings().one())


def hora(run, segundos):
    return simulation.virtual_now(run, LUNES + timedelta(seconds=segundos)).strftime("%Y-%m-%d %H:%M")


def test_el_reloj_pasa_al_dia_siguiente_y_saltea_el_fin_de_semana(rueda):
    run = rueda(time(10, 0))
    assert [hora(run, s) for s in (12, 17, 19)] == ["2026-12-21 16:00", "2026-12-22 10:00", "2026-12-22 11:00"]
    assert hora(run, 17 * 4) == "2026-12-25 10:00" and hora(run, 17 * 5) == "2026-12-28 10:00"  # viernes y lunes
    assert hora(run, 17 * 5 * 52) == "2027-12-20 10:00"
    assert hora({**run, "virtual_anchor": int(LUNES.replace(hour=22).timestamp())}, 1) == "2026-12-22 10:20"  # de noche no espera


def test_los_precios_siguen_a_los_del_dia_anterior():
    def rueda(dia, hora="18:00", curva=7):
        return {a["symbol"]: a for a in scenario.snapshot(f"{dia} {hora}", scripted=False, curva=curva, desde="2026-12-21")["assets"]}
    lunes, martes, miercoles = (rueda(f"2026-12-{d}") for d in (21, 22, 23))
    unico = {a["symbol"]: a for a in scenario.snapshot("2026-12-21 18:00", scripted=False, curva=7)["assets"]}
    assert lunes == unico  # el primer día es el de siempre
    movidas = scenario.en_juego("2026-12-22", 7)
    for s, a in martes.items():
        cierre = lunes[s]["prices"][-1]
        assert a["annual"][-2] == cierre and a["annual"][:-2] == lunes[s]["annual"][1:-1] and len(a["annual"]) == 250
        assert abs(a["prices"][0] / cierre - 1) < (.051 if s in movidas else .045)
        assert miercoles[s]["annual"][-3:-1] == [cierre, a["prices"][-1]]
        assert a["annual_volume"][-1] == sum(lunes[s]["volume"])
        assert rueda("2026-12-22", "12:00")[s]["prices"] == a["prices"][:19]
    assert rueda("2026-12-22", curva=0)["EDN"]["prices"] != martes["EDN"]["prices"]
    scenario._CADENAS.clear()  # al reiniciar Broker salen los mismos precios, aunque se pida directamente un día lejano
    assert rueda("2026-12-23") == miercoles


def test_avanza_varios_dias_sin_saltear_cortes_y_cada_dia_empieza_su_historial(rueda, db):
    rueda()
    for s in range(2, 44, 2):  # tres ruedas a 30 minutos por segundo
        tick(db, LUNES + timedelta(seconds=s), "acc1")
    vistos = cortes(db)
    dias = sorted({s[:10] for s in vistos})
    assert dias == ["2026-12-21", "2026-12-22", "2026-12-23", "2026-12-24"][:len(dias)] and len(dias) >= 3
    assert [s for s in vistos if s < dias[-1]] == [f"{d} 18:00" for d in dias[:-1]]  # del pasado queda el cierre
    with db.connect() as c:
        cierre = c.scalar(sa.select(sim_cuts.c.data).where(sim_cuts.c.stamp == f"{dias[1]} 18:00"))
        horas = [d["stamp"] for d in cierre["dayDecisions"]]
        assert set(horas) == {f"{m // 60}:{m % 60:02d}" for m in range(640, 1080, 10)}  # todos los cortes de ese día y solo de ese
        assert c.scalar(sa.select(sa.func.count()).select_from(sim_events).where(sim_events.c.key.like(f"cycle-%@{dias[1]}")))
        run = actual(c)
        agenda = simulation.agenda(c, run, datetime(2026, 12, 30, 10, 0, tzinfo=ZONE))
        assert all(x["status"] == "pending" for x in agenda)  # un día nuevo no arrastra la agenda del anterior


def test_un_lote_comprado_un_dia_sigue_en_cartera_al_otro(rueda, db):
    run = rueda()
    with db.begin() as c:
        c.execute(store.sim_orders.insert().values(
            run_id=run["id"], account_id="acc1", symbol="EDN", side="COMPRA", kind="INMEDIATA", qty=1, filled_qty=0, reserved=0,
            state="PENDIENTE", created_stamp="2026-12-21 10:30", created_index=0, processed_index=0))
    for s in range(2, 24, 2):
        tick(db, LUNES + timedelta(seconds=s), "acc1")
    with db.connect() as c:
        assert c.scalar(sa.select(sim_lots.c.opened_stamp)).startswith("2026-12-21")
        data = c.scalar(sa.select(sim_cuts.c.data).order_by(sim_cuts.c.stamp.desc()))
    lote = next(a for a in data["assets"] if a["symbol"] == "EDN")["lots"][0]
    orden = next(o for o in data["orders"] if o["symbol"] == "EDN")
    assert lote["day"] == orden["day"] == "2026-12-21" and lote["price"] == orden["fills"][0]["price"]
    assert cortes(db)[-1] >= "2026-12-22"


def test_si_broker_estuvo_apagado_sigue_donde_quedo(rueda, db):
    rueda(speed=600)
    tick(db, LUNES + timedelta(seconds=6), "acc1")
    assert cortes(db)[-1] == "2026-12-21 11:30"
    tick(db, LUNES + timedelta(hours=9), "acc1")
    assert cortes(db)[-1] == "2026-12-21 11:40"
    tick(db, LUNES + timedelta(hours=9, seconds=2), "acc1")
    assert cortes(db)[-1] == "2026-12-21 12:00"


def test_en_pausa_el_reloj_se_detiene(rueda, db):
    run = rueda(speed=600, paused=True)
    assert hora(run, 5000) == "2026-12-21 10:30"
    with db.begin() as c:
        run = simulation.fijar_reloj(c, run, LUNES + timedelta(hours=2), simulation.reloj(c, run, LUNES + timedelta(hours=2)))
        assert actual(c)["paused_at"] is None and actual(c)["first_day"] == "2026-12-21"
    assert hora(run, 7200 + 3) == "2026-12-21 11:00"


def test_la_limpieza_deja_las_ordenes_y_no_toca_otras_simulaciones(rueda, db):
    run = rueda()

    def anotar(c, dia, kind, **k):
        return central_log.record(c, "acc1", day=dia, mode="simulacion", level="3", component="x", kind=kind, **k)
    with db.begin() as c:
        previa = anotar(c, "2026-12-21", central_log.DECISION)
        vieja, orden, reciente = (anotar(c, "2026-12-22", central_log.DECISION), anotar(c, "2026-12-22", central_log.ORDEN),
                                  anotar(c, "2027-01-08", central_log.DECISION))
        con_orden = anotar(c, "2026-12-22", central_log.DECISION)
        c.execute(store.sim_orders.insert().values(
            run_id=run["id"], account_id="acc1", symbol="EDN", side="COMPRA", kind="INMEDIATA", qty=1, filled_qty=0, reserved=0,
            state="VENCIDA", created_stamp="2026-12-22 10:40", created_index=0, processed_index=0, decision_id=con_orden))
        simulation.olvidar_detalle(c, run, "2027-01-11")
        quedan = set(c.scalars(sa.select(store.central_log.c.id)))
    assert {previa, orden, reciente, con_orden} <= quedan and vieja not in quedan


def test_las_noticias_no_frenan_ni_gastan_en_los_dias_siguientes(rueda, db):
    from backend import news
    rueda()
    with db.connect() as c:
        manana = LUNES + timedelta(days=1)
        assert news.jornada_de_noticias(c, "acc1", manana) == LUNES
        assert news.startup_state(c, "acc1", manana)["sessionDay"] == "2026-12-21"
        assert news._dia_continuado(c, "acc1", manana) and not news._dia_continuado(c, "acc1", LUNES)


def test_velocidad_nueva_y_pausa_desde_el_panel(news_setup):  # noqa: F811
    _, _, _, api = news_setup
    estado = api.get("/api/status").json()
    r = api.post("/api/simulation/start", json={"clock": "10:30", "revision": estado["revision"], "speed": 900})
    assert r.status_code == 200
    estado = api.get("/api/status").json()
    assert estado["simulation"]["speed"] == 900 and estado["simulation"]["stopped"] == estado["paused"]
    api.post("/api/control", json={"paused": True, "revision": estado["revision"]})
    assert api.get("/api/status").json()["simulation"]["stopped"]


def test_una_base_anterior_recibe_las_columnas(tmp_path):
    engine = sa.create_engine("sqlite:///" + str(tmp_path / "vieja.db"))
    store.initialize(engine)
    with engine.begin() as c:
        for columna in ("first_day", "started_at", "paused_at", "one_day"):
            c.execute(sa.text(f"ALTER TABLE broker_sim_runs DROP COLUMN {columna}"))
    store.initialize(engine)
    with engine.connect() as c:
        assert {"first_day", "started_at", "paused_at", "one_day"} <= {x["name"] for x in sa.inspect(c).get_columns("broker_sim_runs")}
    assert simulation.primer_dia({"virtual_anchor": int(LUNES.timestamp())}) == date(2026, 12, 21).isoformat()


def test_un_solo_dia_se_detiene_con_el_cierre_hecho(rueda, db):
    rueda(speed=900, one_day=True)
    for s in range(1, 60):
        tick(db, LUNES + timedelta(seconds=s), "acc1")
    assert cortes(db)[-1] == "2026-12-21 18:00" and len(cortes(db)) == 46
    with db.connect() as c:
        run, cuenta = actual(c), c.execute(sa.select(state)).mappings().one()
        assert cuenta["paused"] and cuenta["revision"] == 1
        assert hora(run, 9000) == "2026-12-21 18:10" and simulation.dia_terminado(c, run)
        assert {"close", "calibration"} <= set(c.scalars(sa.select(sim_events.c.phase)))


def test_un_solo_dia_al_reanudar_hace_el_siguiente_y_vuelve_a_detenerse(rueda, db):
    rueda(speed=900, one_day=True)
    for vuelta, dia in enumerate(("2026-12-21", "2026-12-22")):
        inicio = LUNES + timedelta(hours=vuelta)
        if vuelta:
            with db.begin() as c:
                simulation.fijar_reloj(c, actual(c), inicio, simulation.al_reanudar(c, actual(c), inicio))
                c.execute(state.update().values(paused=False))
        for s in range(1, 60):
            tick(db, inicio + timedelta(seconds=s), "acc1")
        assert cortes(db)[-1] == f"{dia} 18:00"
        with db.connect() as c:
            assert c.scalar(sa.select(state.c.paused))


def test_un_solo_dia_pausado_a_mitad_sigue_en_el_mismo(rueda, db):
    rueda(speed=900, one_day=True)
    tick(db, LUNES + timedelta(seconds=6), "acc1")
    with db.begin() as c:
        run = simulation.fijar_reloj(c, actual(c), LUNES + timedelta(seconds=6), simulation.reloj(c, actual(c), LUNES + timedelta(seconds=6)), detenido=True)
        assert not simulation.dia_terminado(c, run)
        assert simulation.al_reanudar(c, run, LUNES + timedelta(hours=1)).strftime("%Y-%m-%d %H:%M") == "2026-12-21 12:00"


def test_un_solo_dia_se_elige_desde_el_panel(news_setup):  # noqa: F811
    _, _, _, api = news_setup
    for pedido in (True, False):
        estado = api.get("/api/status").json()
        r = api.post("/api/simulation/start", json={"clock": "10:30", "revision": estado["revision"], "oneDay": pedido})
        assert r.status_code == 200
        rueda = api.get("/api/status").json()["simulation"]
        assert rueda["oneDay"] is pedido and rueda["dayDone"] is False
