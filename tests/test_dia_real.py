"""Simular con un día real grabado (decisión 173): mismos precios y mismas decisiones que en Real, sin ver lo que viene después."""

import copy
import json
from datetime import datetime, time, timedelta

import pytest
import sqlalchemy as sa
from test_iol import CLAVE, DIA, art, base, elegir, iol, jornada_hasta  # noqa: F401
from test_news_cycle import setup as news_setup  # noqa: F401

from backend import dia_real, empresas_sim, expertos_sim, historial, news, simulation
from backend.iol import cuentas, jornada, mercado, repaso
from backend.scenario import ASSETS
from backend.store import (
    accounts,
    market_daily,
    market_ticks,
    replay_days,
    sim_cuts,
    sim_runs,
    state,
)
from backend.store import central_log as registro
from backend.worker import ZONE

OTRO = "2026-12-28"  # el siguiente grabado, con días hábiles sin grabar en el medio
AHORA = datetime(2026, 12, 29, 9, 0, tzinfo=ZONE)
SIMBOLOS = [a[0] for a in ASSETS]


def grabar(db, dia, desde=630, hasta=1080, simbolos=SIMBOLOS):
    """Una cotización por minuto, que sube un peso por vez; el volumen también crece."""
    with db.begin() as c:
        c.execute(market_ticks.insert(), [
            {"symbol": s, "day": dia, "second": m * 60 + 5, "price": 100_000 + 100 * (m - 630), "volume": 1000 * (m - 629),
             "open_price": 100_000, "high_price": 100_000 + 100 * (m - 630), "low_price": 100_000}
            for s in simbolos for m in range(desde, hasta + 1)])
        if not c.scalar(sa.select(market_daily.c.day).limit(1)):
            c.execute(market_daily.insert(), [
                {"symbol": s, "day": f"2026-{mes:02d}-{d:02d}", "close": 90_000 + d * 100, "volume": 500_000, "fetched": dia}
                for s in SIMBOLOS for mes in range(6, 13) for d in range(1, 29)])


def ver(db, stamp, cuenta="acc1"):
    with db.connect() as c:
        return {a["symbol"]: a for a in dia_real.snapshot(c, cuenta, stamp, empresas_sim.seguidas(c, cuenta))["assets"]}


def empezar(db, dia=DIA, hora=time(10, 30), speed=600, **k):
    with db.begin() as c:
        run = simulation.start(c, "acc1", hora, AHORA, day=datetime.fromisoformat(dia).date(), speed=speed, replay=True, **k)
        news.select_mode(c, "acc1", "simulation")
    return run["id"]


def avanzar(db, segundos):
    with db.begin() as c:
        simulation.advance(c, dict(simulation.active_run(c, "acc1")), AHORA + timedelta(seconds=segundos))


def cierre(db, run_id, dia=DIA):
    with db.connect() as c:
        return c.scalar(sa.select(sim_cuts.c.data).where(sim_cuts.c.run_id == run_id, sim_cuts.c.stamp == f"{dia} 18:00"))


@pytest.fixture
def marcha(base):  # noqa: F811
    with base.begin() as c:
        c.execute(state.update().values(paused=False))
    return base


def test_repite_la_jornada_real_y_tambien_desde_el_archivo(marcha, iol, cada_10):  # noqa: F811
    db = marcha
    cuentas.conectar(db, "acc1", "usuario", CLAVE, art("10:00:00"))
    elegir(db, "aziz")
    jornada_hasta(iol, db, "18:01:05")
    with db.connect() as c:
        real = jornada.rueda(c, "acc1")
        archivo = json.loads(json.dumps(repaso.archivo(c, "acc1", real, DIA)))
    vivo, run = cierre(db, real["id"]), empezar(db)
    avanzar(db, 60)
    simulado = cierre(db, run)

    def precios(vista):
        return {a["symbol"]: {k: a[k] for k in ("prices", "volume", "curve", "lows", "highs", "missing", "annual", "annual_dates", "annual_volume")} for a in vista["assets"]}

    def decididas(vista):
        return [(d["stamp"], d["symbol"], d["intencion"], d["accion"], d["estimado"]) for d in vista["dayDecisions"]]
    assert precios(simulado) == precios(vivo) and decididas(simulado) == decididas(vivo) and decididas(vivo)
    assert "iol_cash" not in simulado  # la plata es la de Parámetros
    with db.connect() as c:
        assert "simulacion" in set(c.scalars(sa.select(registro.c.mode).distinct()))

    # otra PC: sin nada grabado, solo con el archivo
    with db.begin() as c:
        c.execute(market_ticks.delete())
        c.execute(market_daily.delete())
        assert dia_real.dias(c, "acc1", AHORA) == []
        # decisión 182: lleva los gráficos Semanal y Mensual; uno descargado antes, sin eso, carga lo mismo
        viejo = {**archivo, "precios": [{k: v for k, v in p.items() if k not in ("weekly", "monthly")} for p in archivo["precios"]]}
        assert all(p[k]["closes"] and ("trend" in p[k]) for p in archivo["precios"] for k in ("weekly", "monthly"))
        dia_real.traer(c, "acc1", viejo, AHORA)
        antes = c.execute(sa.select(replay_days).order_by(replay_days.c.symbol)).all()
        assert dia_real.traer(c, "acc1", archivo, AHORA)[0] == DIA
        assert c.execute(sa.select(replay_days).order_by(replay_days.c.symbol)).all() == antes
        assert dia_real.dias(c, "acc1", AHORA) == [DIA] and dia_real.dias(c, "acc2", AHORA) == []  # es de quien lo trajo
        assert mercado.dias_guardados(c) == []  # no se mezcla con lo que toma la jornada real
    run = empezar(db)
    avanzar(db, 60)
    assert precios(cierre(db, run)) == precios(vivo) and decididas(cierre(db, run)) == decididas(vivo)


def test_en_cada_corte_no_se_ve_nada_posterior(base):  # noqa: F811
    grabar(base, DIA)
    for hora in ("10:00", "10:30", "13:20", "17:50"):
        antes = ver(base, f"{DIA} {hora}")
        with base.connect() as c, c.begin() as t:
            limite = (int(hora[:2]) * 60 + int(hora[3:])) * 60 + mercado.TOLERANCIA
            c.execute(market_ticks.update().where(market_ticks.c.second > limite).values(price=1, high_price=1, low_price=1, volume=1))
            c.execute(market_daily.update().where(market_daily.c.day >= DIA).values(close=1))
            otra = {a["symbol"]: a for a in dia_real.snapshot(c, "acc1", f"{DIA} {hora}", empresas_sim.seguidas(c, "acc1"))["assets"]}
            t.rollback()
        assert otra == antes and max(antes["EDN"]["annual_dates"]) < DIA
    previa = ver(base, f"{DIA} 10:00")["EDN"]
    assert previa["preopen"] and previa["prices"] == [previa["annual"][-2]]  # antes de abrir, el último cierre


def test_lo_que_no_se_grabo_queda_en_blanco_y_no_decide(base):  # noqa: F811
    grabar(base, DIA, desde=720)
    temprano, despues = ver(base, f"{DIA} 11:00")["EDN"], ver(base, f"{DIA} 12:30")["EDN"]
    assert temprano["stale"] and temprano["missing"] == list(range(7)) and not despues["stale"]
    assert set(range(1, 18)) <= set(despues["missing"])
    with base.connect() as c:
        assert dia_real.disponibles(c, "acc1", AHORA) == [{"day": DIA, "symbols": SIMBOLOS, "coverage": 80}]


def test_sigue_con_el_proximo_dia_grabado_y_al_final_se_detiene(marcha, monkeypatch):
    db = marcha
    grabar(db, DIA)
    grabar(db, OTRO)
    run = empezar(db)
    avanzar(db, 60)  # termina el primero y pasa al siguiente
    with db.connect() as c:
        r = dict(simulation.active_run(c, "acc1"))
        assert simulation.reloj(c, r, AHORA + timedelta(seconds=60)).strftime("%Y-%m-%d %H:%M") == f"{OTRO} 10:00"
        assert simulation.primer_dia(r) == DIA
    avanzar(db, 130)
    assert cierre(db, run, OTRO)["assets"][0]["annual_dates"][-1] < OTRO
    with db.connect() as c:
        r = dict(simulation.active_run(c, "acc1"))
        assert simulation.dia_terminado(c, r) and simulation.al_reanudar(c, r, AHORA) is None  # no quedan
        assert c.scalar(sa.select(state.c.paused).where(state.c.account_id == "acc1"))
        monkeypatch.setattr(historial, "terminada", lambda dia, now=None: True)  # el reloj de la PC de pruebas es anterior
        assert simulation.dias_recorridos(c, r, DIA, OTRO) == [DIA, OTRO]
        assert news._dia_continuado(c, "acc1", art("11:00:00"))  # no gasta la cuota en noticias de otra fecha


def test_detenerse_y_reanudar_sigue_con_el_proximo_grabado(marcha):
    db = marcha
    grabar(db, DIA)
    grabar(db, OTRO)
    empezar(db, one_day=True)
    avanzar(db, 60)
    with db.connect() as c:
        r = dict(simulation.active_run(c, "acc1"))
        assert r["paused_at"] and simulation.al_reanudar(c, r, AHORA).strftime("%Y-%m-%d %H:%M") == f"{OTRO} 10:00"


def test_todas_las_estrategias_se_comparan_sobre_el_mismo_dia(marcha):
    db = marcha
    grabar(db, DIA)
    run = empezar(db, hora=time(17, 30))
    avanzar(db, 10)
    expertos = expertos_sim.Expertos(db)
    assert not expertos.paso()  # decisión 270: terminó antes de abrir Broker, así que no arranca sola
    expertos.vistas.add(run)
    while expertos.paso():
        pass
    with db.connect() as c:
        r = expertos_sim.comparacion(c, run, DIA)
    assert r["cierre"] == "18:00" and {e["estrategia"] for e in r["estrategias"]} == set(cuentas.elegibles(simulacion=True))


def test_la_rueda_de_hoy_se_ofrece_cuando_termina(base):  # noqa: F811
    grabar(base, DIA)
    with base.connect() as c:
        assert dia_real.dias(c, "acc1", art("15:00:00")) == [] and dia_real.dias(c, "acc1", art("18:05:00")) == [DIA]


ARCHIVO = {"formato": "broker-jornada-1", "dia": DIA, "precios": [
    {"symbol": "EDN", "prices": [100, 101, 101, 103], "volume_day": [5, 9, 9, 20], "missing": [2],
     "annual": [90, 95, 103], "annual_dates": ["2026-12-18", "2026-12-21"], "annual_volume": [10, 20]}]}


def test_archivo_anterior_sin_cada_cotizacion(base):  # noqa: F811
    with base.begin() as c:
        assert dia_real.traer(c, "acc1", {**ARCHIVO, "precios": [*ARCHIVO["precios"], {**ARCHIVO["precios"][0], "symbol": "ZZZ"}]}, AHORA) == (DIA, ["EDN"], ["ZZZ"])
        dia_real.traer(c, "acc1", ARCHIVO, AHORA)  # traerlo de nuevo lo reemplaza
        assert c.scalar(sa.select(sa.func.count()).select_from(replay_days)) == 1
    a = ver(base, f"{DIA} 10:45")["EDN"]
    assert a["prices"] == [100, 101, 101, 103] and a["volume_day"] == [5, 9, 9, 20] and a["missing"] == [2] and a["annual"] == [90, 95, 103]


@pytest.mark.parametrize("cambio, aviso", [
    ({"formato": "otro"}, "no es de"), ({"fuente": "simulación"}, "es de una simulación"), ({"dia": "ayer"}, "incompleto"),
    ({"dia": "2027-01-05"}, "todavía no terminó"), ({"precios": []}, "incompleto"), ({"precios": [{"symbol": "EDN"}]}, "incompleto")])
def test_archivos_que_no_sirven(base, cambio, aviso):  # noqa: F811
    with base.begin() as c, pytest.raises(ValueError, match=aviso):
        dia_real.traer(c, "acc1", {**ARCHIVO, **cambio}, AHORA)
    malo = copy.deepcopy(ARCHIVO)
    malo["precios"][0]["prices"][1] = "101"
    with base.begin() as c, pytest.raises(ValueError, match="incompleto"):
        dia_real.traer(c, "acc1", malo, AHORA)


def test_elegir_el_dia_desde_la_pantalla(news_setup, monkeypatch):  # noqa: F811
    db, _, _, api = news_setup
    grabar(db, "2020-01-02")
    with db.begin() as c:
        c.execute(market_daily.update().values(day=sa.func.replace(market_daily.c.day, "2026-", "2019-")))
    assert [d["day"] for d in api.get("/api/simulation/days").json()] == ["2020-01-02"]

    def iniciar(**extra):
        return api.post("/api/simulation/start", json={"clock": "11:00", "revision": api.get("/api/status").json()["revision"], **extra})
    assert iniciar(day="2020-01-03").status_code == 400
    assert iniciar(day="2020-01-02").status_code == 200
    s = api.get("/api/status").json()
    assert s["simulation"]["replay"] == "2020-01-02" and s["stamps"] == ["2020-01-02 11:00"]
    assert iniciar(repeatCurve=True).status_code == 200  # al azar después de un día real: no hay curva para repetir
    s = api.get("/api/status").json()["simulation"]
    assert s["replay"] is None and s["curve"]
    viejo = {**ARCHIVO, "dia": "2020-01-06", "precios": [{**ARCHIVO["precios"][0], "annual_dates": ["2020-01-02", "2020-01-03"]}]}
    r = api.post("/api/simulation/days", json={**ARCHIVO, "fuente": "simulación"})
    assert r.status_code == 400 and "simulación" in r.json()["detail"]
    assert api.post("/api/simulation/days", json=viejo).json() == {"day": "2020-01-06", "symbols": ["EDN"], "others": []}
    with db.connect() as c:
        assert c.scalar(sa.select(sa.func.count()).select_from(sim_runs)) and c.scalar(sa.select(accounts.c.id).limit(1))


def test_la_historia_vieja_viaja_en_el_archivo():
    """Decisión 179: un día traído de otra PC ve los mismos 5 años que la PC que lo grabó."""
    dias = [(datetime(2023, 1, 2) + timedelta(days=i)).date().isoformat() for i in range(1000)]
    diarias = [{"day": d, "close": 1000 + i, "volume": 1} for i, d in enumerate(dias)]
    p = {**mercado.curva_anual(diarias, 5000), "annual_volume": [1] * mercado.RUEDAS}
    traida = [dict(zip(("day", "close", "volume"), x)) for x in dia_real._historia(json.loads(json.dumps(p)), DIA)]
    assert mercado.curva_anual(traida, 5000) == mercado.curva_anual(diarias, 5000)
