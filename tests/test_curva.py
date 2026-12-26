"""Cada simulación nueva trae otra curva; la misma se puede repetir (decisión 126)."""

from datetime import date, datetime, time
from statistics import mean

import sqlalchemy as sa
from test_news_cycle import setup as news_setup  # noqa: F401

from backend import scenario, simulation, store
from backend.store import accounts, sim_cuts, sim_runs
from backend.worker import ZONE

VIEJOS = [140908, 446204, 4324410, 402986, 1055460]


def precios(stamp="2026-12-21 18:00", **kw):
    return {a["symbol"]: (a["prices"], a["annual"], a["volume"]) for a in scenario.snapshot(stamp, scripted=False, **kw)["assets"]}


def test_la_curva_depende_de_la_fecha_y_del_numero():
    assert precios() == precios(curva=0)  # sin número, la de siempre
    assert precios(curva=7) == precios(curva=7)
    for simbolo, propia in precios(curva=7).items():
        for otra in (precios()[simbolo], precios(curva=8)[simbolo]):
            assert all(a != b for a, b in zip(propia, otra, strict=True))
    # a mitad de la rueda se ve el comienzo de la misma curva, no otra
    assert precios("2026-12-21 12:00", curva=7)["EDN"][0] == precios(curva=7)["EDN"][0][:19]


def test_cada_simulacion_trae_una_o_dos_acciones_en_juego():
    assert scenario.en_juego("2026-12-21", 0) == {}
    for curva in range(1, 30):
        movidas = scenario.en_juego("2026-12-21", curva)
        assert len(movidas) in (1, 2) and movidas == scenario.en_juego("2026-12-21", curva)
        todas = precios(curva=curva)
        for simbolo, (dia, anual, volumen) in todas.items():
            salto = abs(dia[0] / anual[-2] - 1)
            assert (salto >= .024 and sum(volumen) > 6 * 100 * len(volumen)) if simbolo in movidas else max(volumen) <= 2400


def test_los_precios_puestos_a_mano_son_solo_de_la_curva_propia_del_18():
    assert precios("2026-12-18 18:00")["YPFD"][0][24] == 3600000
    assert precios("2026-12-18 18:00", curva=7)["YPFD"][0][24] != 3600000


def test_los_precios_inventados_no_suben_solos():
    """Decisión 206: con la rueda hasta las 18:00, la onda de las curvas viejas las hacía subir cerca de 1 % por día."""
    def suba(desde):
        return mean(scenario.curve("2026-12-21", "EDN", 100_000, scenario.BARRAS - 1, curva=desde + n)[-1] / 1000 - 100 for n in range(1000))
    assert abs(suba(scenario.SIN_EMPUJE)) < 0.25  # el desvío del promedio es 0,07 %
    assert suba(1) > 0.8


def test_una_simulacion_empezada_antes_conserva_sus_precios():
    """Valores de la versión anterior a la decisión 206: cambiarlos movería los precios de una simulación en curso."""
    assert [a["prices"][-1] for a in scenario.snapshot("2027-01-05 18:00", scripted=False, curva=4821, desde="2026-12-28")["assets"]] == VIEJOS


def test_los_cortes_usan_la_curva_de_su_rueda(db):
    store.initialize(db)
    with db.begin() as c:
        c.execute(accounts.insert().values(id="acc1", google_sub="acc1", email="a@example.test"))
        real = datetime(2026, 12, 21, 9, 0, tzinfo=ZONE)
        simulation.start(c, "acc1", time(11, 0), real, day=date(2026, 12, 21), curve=7)
        datos = c.scalar(sa.select(sim_cuts.c.data))
    assert {a["symbol"]: a["prices"] for a in datos["assets"]} == {
        k: v[0] for k, v in precios("2026-12-21 11:00", curva=7).items()}


def test_nueva_simulacion_cambia_la_curva_salvo_que_se_repita(news_setup):  # noqa: F811
    db, _, _, api = news_setup

    def iniciar(**extra):
        estado = api.get("/api/status").json()
        r = api.post("/api/simulation/start", json={"clock": "11:00", "revision": estado["revision"], **extra})
        assert r.status_code == 200
        with db.connect() as c:
            guardada = c.scalar(sa.select(sim_runs.c.curve).where(sim_runs.c.id == r.json()["runId"]))
        assert api.get("/api/status").json()["simulation"]["curve"] == guardada
        return guardada

    primera, segunda = iniciar(), iniciar()
    assert primera != segunda and min(primera, segunda) >= scenario.SIN_EMPUJE
    assert iniciar(repeatCurve=True) == segunda
    assert iniciar() != segunda


def test_base_anterior_recibe_la_columna(tmp_path):
    engine = sa.create_engine("sqlite:///" + str(tmp_path / "vieja.db"))
    with engine.begin() as c:
        c.execute(sa.text("CREATE TABLE broker_sim_runs (id VARCHAR(32) PRIMARY KEY, account_id VARCHAR, "
                          "real_anchor BIGINT NOT NULL, virtual_anchor BIGINT NOT NULL, speed INTEGER NOT NULL DEFAULT 1)"))
        c.execute(sa.text("INSERT INTO broker_sim_runs VALUES ('r1', 'a', 1, 2, 60)"))
    store.initialize(engine)
    with engine.begin() as c:
        assert c.execute(sa.text("SELECT speed, curve FROM broker_sim_runs WHERE id='r1'")).one() == (60, 0)
