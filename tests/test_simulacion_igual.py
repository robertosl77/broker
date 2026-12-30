"""Decisión 156: la simulación tiene lo mismo que Real. Cambia la fuente, no la operatoria."""

import time
from datetime import datetime, timedelta

import pytest
import sqlalchemy as sa
from test_broker import browser, identity, login

from backend import (
    comparar_sim,
    empresas_sim,
    expertos_sim,
    listas,
    news,
    scenario,
    settings,
    simulation,
    store,
)
from backend.api import create_app
from backend.iol import comparadas, empresas
from backend.iol.cuentas import elegibles
from backend.store import (
    accounts,
    sim_cuts,
    sim_lots,
    sim_runs,
    sim_strategy_cuts,
    state,
)

INICIO = datetime(2026, 12, 21, 10, 33, tzinfo=simulation.ZONE)
CINCO = ["EDN", "GGAL", "YPFD", "PAMP", "AAPL"]


@pytest.fixture
def db(monkeypatch):
    valores = settings.values
    monkeypatch.setattr(settings, "values", lambda c, a=None: {**valores(c, a), "nivel2.interprete": "mecanico", "nivel3.proponente": "mecanico"})
    monkeypatch.setenv("BROKER_GOOGLE_CLIENT_ID", "123-test.apps.googleusercontent.com")
    monkeypatch.setenv("BROKER_ORIGIN", "http://localhost:8000")
    for x in ("BROKER_GOOGLE_OWNER_EMAIL", "BROKER_GOOGLE_SUB"):
        monkeypatch.delenv(x, raising=False)
    e = sa.create_engine("sqlite://", poolclass=sa.pool.StaticPool, connect_args={"check_same_thread": False})
    store.initialize(e)
    with e.begin() as c:
        c.execute(accounts.insert().values(id="a", google_sub="a", email="a@example.test"))
        c.execute(state.insert().values(account_id="a", paused=False, revision=0))
    return e


@pytest.fixture
def api(db):
    with browser(create_app(db, identity)) as c:
        yield c


def simular(db, hasta, speed=600, curva=7):
    """Arranca una simulación y la lleva hasta esa hora simulada."""
    with db.begin() as c:
        run = simulation.start(c, "a", INICIO.time(), INICIO, speed=speed, curve=curva)
        news.select_mode(c, "a", "simulation")
    return run, avanzar(db, run, hasta)


def avanzar(db, run, hasta):
    real = INICIO + timedelta(seconds=(hasta - INICIO).total_seconds() / run["speed"])
    with db.begin() as c:
        simulation.advance(c, run, real)
    return real


def comparar(db):
    e, n = expertos_sim.Expertos(db), 0
    while e.paso():
        n += 1
    return e, n


def ultimo(db, run):
    with db.connect() as c:
        return c.scalar(sa.select(sim_cuts.c.data).where(sim_cuts.c.run_id == run["id"]).order_by(sim_cuts.c.stamp.desc()).limit(1))


def test_agregar_y_archivar_no_toca_real_ni_cambia_las_otras_curvas(db):
    run, _ = simular(db, INICIO.replace(hour=11, minute=5))
    antes = {a["symbol"]: a["prices"] for a in ultimo(db, run)["assets"]}
    empresas_sim.agregar(db, "a", " bma ")
    avanzar(db, run, INICIO.replace(hour=11, minute=15))
    ahora = {a["symbol"]: a["prices"] for a in ultimo(db, run)["assets"]}
    assert list(ahora) == [*CINCO, "BMA"] and all(ahora[s][:len(p)] == p for s, p in antes.items())
    with db.connect() as c:
        assert [x["symbol"] for x in empresas.publico(c, "a", {})["items"]] == CINCO
        parte = empresas_sim.publico(c, "a", {})
    assert parte["items"][-1] == {"symbol": "BMA", "name": "Banco Macro", "kind": "Acción"}
    empresas_sim.archivar(db, "a", "BMA")
    avanzar(db, run, INICIO.replace(hour=11, minute=25))
    assert [a["symbol"] for a in ultimo(db, run)["assets"]] == CINCO
    # al volver, retoma la misma curva
    empresas_sim.agregar(db, "a", "BMA")
    avanzar(db, run, INICIO.replace(hour=11, minute=35))
    vuelta = {a["symbol"]: a["prices"] for a in ultimo(db, run)["assets"]}["BMA"]
    assert vuelta[:len(ahora["BMA"])] == ahora["BMA"]


def test_el_precio_de_partida_es_el_ultimo_cierre_guardado(db):
    with db.begin() as c:
        c.execute(store.market_daily.insert().values(symbol="BMA", day="2026-12-18", close=1_234_500, volume=1, fetched="2026-12-21"))
    empresas_sim.agregar(db, "a", "BMA")
    empresas_sim.agregar(db, "a", "ZZZ")
    with db.connect() as c:
        filas = {s: (n, p) for s, n, _, p in empresas_sim.seguidas(c, "a")}
    assert filas["BMA"][1] == 1_234_500
    assert filas["ZZZ"][0] == "ZZZ" and 100_000 <= filas["ZZZ"][1] <= 5_000_000


def test_no_deja_agregar_de_mas_ni_archivar_lo_comprado(db):
    run, _ = simular(db, INICIO.replace(hour=10, minute=45))
    for malo in ("EDN", "no vale", ""):
        with pytest.raises(ValueError):
            empresas_sim.agregar(db, "a", malo)
    with db.begin() as c:
        c.execute(store.settings.insert().values(key=empresas.MAXIMO, value=5, updated_at=0, updated_by="a"))
    with pytest.raises(ValueError, match="hasta 5"):
        empresas_sim.agregar(db, "a", "BMA")
    with db.begin() as c:
        c.execute(sim_lots.insert().values(run_id=run["id"], symbol="EDN", state="ABIERTO", **{
            k.name: 1 if isinstance(k.type, (sa.Integer, sa.BigInteger)) else "x" for k in sim_lots.c
            if not k.nullable and not k.primary_key and k.name not in ("run_id", "symbol", "state")}))
    with pytest.raises(ValueError, match="comprada"):
        empresas_sim.archivar(db, "a", "EDN")


def test_cada_estrategia_recorre_la_misma_simulacion(db):
    run, _ = simular(db, INICIO.replace(hour=13, minute=5))
    _, n = comparar(db)
    vivo = ultimo(db, run)
    with db.connect() as c:
        cortes = c.scalars(sa.select(sim_cuts.c.stamp).where(sim_cuts.c.run_id == run["id"])).all()
        en_uso = c.scalar(sa.select(sim_strategy_cuts.c.strategy_id).where(sim_strategy_cuts.c.strategy_id == vivo["strategy"]).limit(1))
        igual = comparadas.leer(c, en_uso, "2026-12-21", run["id"])
        otras = {i: comparadas.leer(c, i, "2026-12-21", run["id"]) for i in elegibles(simulacion=True)}
        assert expertos_sim.comparacion(c, run["id"], "2026-12-21")["ruedas"] == [0]
        assert set(c.scalars(sa.select(sim_strategy_cuts.c.run_id))) == {run["id"]}  # Real queda como estaba
    # cada autor con su frecuencia (decisiones 261) y 265): Murphy, con los mismos cortes que la simulación; los demás, cada 5
    assert {i: len({p["stamp"] for p in o["projections"]}) for i, o in otras.items()} == {i: len(cortes) if i.startswith("murphy") else 31 for i in otras}
    assert n == sum(len(cortes) if i.startswith("murphy") else 31 for i in otras) and all(o["stamp"] >= max(cortes) for o in otras.values())
    # la que opera, recorrida aparte, decide lo mismo que la simulación
    assert [(d["symbol"], d["intencion"], d["accion"]) for d in igual["decisions"]] == [(d["symbol"], d["intencion"], d["accion"]) for d in vivo["dayDecisions"]]
    with db.connect() as c:  # decisión 158: cada botón muestra lo de la empresa elegida; sumadas dan el total
        filas = comparadas.resumen(c, run, "2026-12-21", en_uso)
    assert len(filas) == len(elegibles(simulacion=True)) and all(set(f["companies"]) == {a["symbol"] for a in vivo["assets"]} for f in filas)
    assert all(sum(x["result"] for x in f["companies"].values()) == f["result"] for f in filas)
    assert igual["projections"] and {p["autor"] for p in otras["murphy"]["projections"]} == {"murphy"}


def test_en_real_no_se_calcula_la_simulacion_y_se_conserva_la_anterior(db):
    run, _ = simular(db, INICIO.replace(hour=10, minute=45))
    with db.begin() as c:
        news.select_mode(c, "a", "real")
    assert comparar(db)[1] == 0
    with db.begin() as c:
        news.select_mode(c, "a", "simulation")
    assert comparar(db)[1] > 0
    nueva, _ = simular(db, INICIO.replace(hour=10, minute=45), curva=8)
    comparar(db)
    with db.connect() as c:
        assert set(c.scalars(sa.select(sim_strategy_cuts.c.run_id))) == {nueva["id"], run["id"]}
        c.commit()
        c.execute(sim_runs.update().where(sim_runs.c.id == run["id"]).values(started_at=0))  # la más vieja
        c.commit()
    otra, _ = simular(db, INICIO.replace(hour=10, minute=45), curva=9)
    comparar(db)
    with db.connect() as c:  # solo la anterior (decisión 281)
        assert set(c.scalars(sa.select(sim_strategy_cuts.c.run_id))) == {otra["id"], nueva["id"]}


def test_el_reloj_acelerado_no_espera_a_las_estrategias(db):
    """Decisión 273: la comparación queda atrás sin frenar; la hora que se muestra no se despega del último corte."""
    run, real = simular(db, INICIO.replace(hour=11, minute=5))
    comparar(db)
    lejos = real + timedelta(seconds=15)  # 15 segundos a 10 minutos cada uno: las 13:35
    with db.begin() as c:
        c.execute(sim_strategy_cuts.update().values(made_at=int(lejos.timestamp())))
        reloj, visible = simulation.reloj(c, run, lejos), simulation.hora_visible(c, run, lejos)
        normal = simulation.hora_visible(c, {**run, "speed": 1}, lejos)
        ultimo = c.scalar(sa.select(sa.func.max(sim_cuts.c.stamp)))
    assert reloj == simulation.virtual_now(run, lejos)
    assert (visible - datetime.strptime(ultimo, "%Y-%m-%d %H:%M").replace(tzinfo=simulation.ZONE)) == timedelta(minutes=simulation.ADELANTO)
    assert normal == simulation.virtual_now({**run, "speed": 1}, lejos)


def test_pasa_de_dia_aunque_la_comparacion_no_haya_terminado(db, cada_10):
    """El caso de Roberto (30/12/2026): quedaba en las 18:10 hasta que las demás estrategias llegaran al cierre."""
    run, real = simular(db, INICIO.replace(hour=11, minute=5))
    comparar(db)
    for s in range(1, 120):
        ahora = real + timedelta(seconds=s)
        with db.begin() as c:
            c.execute(sim_strategy_cuts.update().values(made_at=int(ahora.timestamp())))  # siguen calculando, en el día anterior
            simulation.advance(c, simulation.active_run(c, "a"), ahora)
            reloj, ultimo = simulation.hora_visible(c, simulation.active_run(c, "a"), ahora), c.scalar(sa.select(sa.func.max(sim_cuts.c.stamp)))
        if ultimo > "2026-12-22 10:30":
            break
    assert ultimo[:10] == reloj.date().isoformat() == "2026-12-22"
    assert comparar(db)[1] > 0  # lo que faltaba comparar se completa después
    with db.connect() as c:
        assert all(comparadas.ultima(c, i, "2026-12-21", run["id"]).stamp.endswith("18:00") for i in elegibles(simulacion=True))


def _comparado(db):
    t = sim_strategy_cuts.c
    with db.connect() as c:
        return c.execute(sa.select(t.strategy_id, t.stamp, t.data).order_by(t.strategy_id, t.stamp)).all()


def test_al_reabrir_broker_la_comparacion_retoma_donde_quedo(db, cada_10):
    """Decisión 281: cortada a la mitad y retomada da lo mismo que de corrido, sin repetir lo hecho."""
    simular(db, INICIO.replace(hour=12, minute=5))
    _, todos = comparar(db)
    de_corrido = _comparado(db)
    with db.begin() as c:
        c.execute(sim_strategy_cuts.delete())
    e = expertos_sim.Expertos(db)
    for _ in range(todos // 2):
        assert e.paso()
    e.cerrar()
    assert comparar(db)[1] == todos - todos // 2
    assert _comparado(db) == de_corrido


def test_cada_estrategia_en_un_solo_grupo():
    for n in range(1, 9):
        grupos = comparar_sim.repartir(n)
        assert len(grupos) == min(n, len(elegibles(simulacion=True))) and all(grupos)
        assert sorted(i for g in grupos for i in g) == sorted(elegibles(simulacion=True))
    # decide cada minuto: pesa tanto como los demás juntos, así que a lo sumo lo acompaña el más liviano
    assert ["aziz", "murphy_plazo"] in comparar_sim.repartir(2)


def test_la_comparacion_corre_en_procesos_aparte_y_se_cierra_al_pausar(tmp_path, monkeypatch, cada_10):
    ruta = f"sqlite:///{(tmp_path / 'b.db').as_posix()}"
    monkeypatch.setenv("BROKER_DEMO_DB", ruta)
    propia = store.connect()
    store.initialize(propia)
    with propia.begin() as c:
        c.execute(accounts.insert().values(id="a", google_sub="a", email="a@example.test"))
        c.execute(state.insert().values(account_id="a", paused=False, revision=0))
        c.execute(store.settings.insert(), [{"key": k, "value": "mecanico", "updated_at": 0, "updated_by": "a"} for k in ("nivel2.interprete", "nivel3.proponente")])
    simular(propia, INICIO.replace(hour=10, minute=45))
    equipo = comparar_sim.Equipo(propia, 2)
    try:
        assert equipo.revisar() and len(equipo.procesos) == 2
        limite = time.monotonic() + 60
        while time.monotonic() < limite and {i for i, *_ in _comparado(propia)} != set(elegibles(simulacion=True)):
            time.sleep(0.5)
        assert {i for i, *_ in _comparado(propia)} == set(elegibles(simulacion=True))
        procesos = [p for _, p, _ in equipo.procesos]
        with propia.begin() as c:
            c.execute(state.update().values(paused=True))
        assert not equipo.revisar() and not any(p.is_alive() for p in procesos)
        with propia.connect() as c:
            assert set(c.scalars(sa.select(store.sim_strategy_states.c.strategy_id))) == set(elegibles(simulacion=True))
    finally:
        equipo.cerrar()
        propia.dispose()


def test_el_ciclo_de_analisis_queda_marcado_aunque_los_cortes_se_hagan_de_corrido(db):
    """El reloj llegó a las 18:10 con cortes atrasados: antes el paso quedaba sin marcar (#135)."""
    run, real = simular(db, INICIO.replace(hour=10, minute=45))
    with db.begin() as c:
        ahora = real + timedelta(minutes=2)
        c.execute(sim_runs.update().values(one_day=1))
        assert simulation.advance(c, simulation.active_run(c, "a"), ahora, 0) is None  # solo hizo un corte
        agenda = {x["key"]: x["status"] for x in simulation.agenda(c, run, INICIO)}
        assert agenda["open"] == "ok" and agenda["close"] == agenda["calibration"] == "pending"  # todavía faltan cortes
        simulation.advance(c, simulation.active_run(c, "a"), real + timedelta(minutes=3))
        assert {x["key"]: x["status"] for x in simulation.agenda(c, run, INICIO)}.items() >= {"cycle": "ok", "close": "ok", "calibration": "ok"}.items()


def test_las_consultas_con_la_simulacion(api, db, monkeypatch):
    login(api, "a")
    monkeypatch.setattr(news, "is_admin", lambda *_: False)
    run, _ = simular(db, INICIO.replace(hour=11, minute=5))
    comparar(db)
    suya = {"runId": run["id"]}
    assert {x["id"] for x in api.get("/api/iol/strategies", params=suya).json()} == set(elegibles(simulacion=True))
    assert api.get("/api/iol/strategy", params={"id": "murphy", **suya}).json()["stamp"].endswith("11:00")
    assert len(api.get("/api/iol/review", params=suya).json()["comparison"]["estrategias"]) == len(elegibles(simulacion=True))
    r = api.get("/api/iol/export", params=suya)
    assert r.json()["fuente"] == "simulación" and r.json()["curva"] == 7 and "broker-simulacion-" in r.headers["content-disposition"]
    assert api.get("/api/iol/strategies", params={"runId": "otra"}).status_code == 404
    # sin `runId` es Real, que acá no tiene jornada
    assert api.get("/api/iol/strategies").json() == [] and api.get("/api/iol/review").json()["live"] is None
    assert api.post("/api/companies/add?mode=simulation", json={"symbol": "BMA"}).json()["items"][-1]["symbol"] == "BMA"
    assert [x["symbol"] for x in api.get("/api/companies").json()["items"]] == CINCO


def test_las_cinco_de_siempre_dan_la_misma_curva():
    assert scenario.snapshot("2026-12-22 12:00", scripted=False, curva=3) == scenario.snapshot(
        "2026-12-22 12:00", scripted=False, curva=3, empresas=scenario.ASSETS)


def _lote(c, run_id, simbolo):
    c.execute(sim_lots.insert().values(run_id=run_id, symbol=simbolo, qty=1, qty_remaining=1, cost_remaining=100_000_000, state="ABIERTO",
                                       order_id=c.execute(store.sim_orders.insert().values(
                                           run_id=run_id, account_id="b", symbol=simbolo, side="COMPRA", kind="INMEDIATA", qty=1, filled_qty=1, reserved=0,
                                           state="EJECUTADA", created_stamp="2026-12-21 10:33", created_index=0, processed_index=0)).inserted_primary_key[0],
                                       opened_stamp="2026-12-21 10:33"))
    orden = c.scalar(sa.select(sim_lots.c.order_id).where(sim_lots.c.run_id == run_id, sim_lots.c.symbol == simbolo))
    c.execute(store.sim_fills.insert().values(run_id=run_id, order_id=orden, stamp="2026-12-21 10:33", bar=0, side="COMPRA", qty=1, price=100_000_000, fee=0))


def test_archivar_mira_la_simulacion_que_se_ve_y_no_la_de_otra_cuenta(db):
    """Decisión 159: «Sin posición» en pantalla y no dejaba archivar, por una compra en la simulación de otra cuenta."""
    with db.begin() as c:
        c.execute(accounts.insert().values(id="b", google_sub="b", email="b@example.test"))
        c.execute(state.insert().values(account_id="b", paused=False, revision=0))
        otra = simulation.start(c, "b", INICIO.time(), INICIO, speed=600, curve=7)
        _lote(c, otra["id"], "GGAL")
        propia = simulation.start(c, "a", INICIO.time(), INICIO, speed=600, curve=7)
        _lote(c, propia["id"], "PAMP")
    with pytest.raises(ValueError, match="comprada"):
        empresas_sim.archivar(db, "a", "PAMP")
    with db.begin() as c:
        propia = simulation.start(c, "a", INICIO.time(), INICIO, speed=600, curve=7, paused=True)
    for s in ("GGAL", "PAMP", "YPFD", "AAPL"):  # con «Nueva simulación» queda libre, también en pausa
        empresas_sim.archivar(db, "a", s)
    with db.begin() as c:
        assert [s for s, *_ in empresas_sim.seguidas(c, "b")] == CINCO  # decisión 168: la lista de la otra no cambia
        # comprada en una lista donde ya estaba archivada: sigue con precio para cerrarla, y no se vuelve a comprar
        for s in ("GGAL", "PAMP", "YPFD", "AAPL"):
            listas.anotar(c, "b", "simulation", s, False)
    avanzar(db, otra, INICIO.replace(hour=12, minute=5))
    vista = ultimo(db, otra)
    assert [(a["symbol"], bool(a.get("archived")), len(a["lots"])) for a in vista["assets"]] == [("EDN", False, len(vista["assets"][0]["lots"])), ("GGAL", True, 1)]
    assert {d["intencion"] for d in vista["dayDecisions"] if d["symbol"] == "GGAL" and d["stamp"] >= "10:50"} == {"VENTA"}
    # al cerrarla, sale del corte
    with db.begin() as c:
        c.execute(sim_lots.update().where(sim_lots.c.symbol == "GGAL").values(state="CERRADO", qty_remaining=0, cost_remaining=0))
        assert empresas_sim.del_corte(c, otra["id"]) == (empresas_sim.seguidas(c, "b"), set())
