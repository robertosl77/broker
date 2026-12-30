"""El último mes real de cada empresa, traído de Yahoo (decisión 195). Las pruebas no salen a internet."""

import ssl
from datetime import datetime, timedelta
from itertools import pairwise

import pytest
import requests
import sqlalchemy as sa
from test_broker import login
from test_dia_real import AHORA, avanzar, empezar, grabar, marcha, ver  # noqa: F401
from test_iol import base  # noqa: F401
from urllib3.exceptions import MaxRetryError

from backend import (
    dia_real,
    empresas_sim,
    historial,
    listas,
    reposo,
    simulation,
    velas,
)
from backend.iol import mercado
from backend.nivel2.python import barras_restantes
from backend.nivel3.tendencia_noticias import precios_inventados
from backend.simulation_inputs import hasta_el_cierre
from backend.store import (
    history_imports,
    imported_days,
    market_daily,
    market_ticks,
    sim_cuts,
    sim_fills,
    sim_lots,
    sim_orders,
    state,
)

DIAS = ["2026-12-21", "2026-12-22", "2026-12-23"]


def barra(dia, hora, cierre=1000.0, volumen=100, **k):
    t = int(datetime.fromisoformat(f"{dia}T{hora}:00-03:00").timestamp())
    return {"t": t, "open": cierre, "high": cierre, "low": cierre, "close": cierre, "volume": volumen} | k


def rueda(dia, precio=lambda i: 1000 + i, desde=0, hasta=72):
    return [barra(dia, f"{11 + i // 12}:{i % 12 * 5:02d}", precio(i), 100, open=precio(i) - 1, high=precio(i) + 2, low=precio(i) - 3) for i in range(desde, hasta)]


@pytest.fixture
def yahoo(monkeypatch):
    """Lo que contestaría Yahoo, por intervalo."""
    respuestas = {"5m": [f for d in DIAS for f in rueda(d)], "1d": [barra(f"2026-{m:02d}-{d:02d}", "11:00", 900 + d) for m in range(6, 12) for d in range(1, 29)]}

    def consultar(simbolo, intervalo, rango):
        r = respuestas.get(intervalo, [])
        if isinstance(r, Exception):
            raise r
        return r
    monkeypatch.setattr(historial, "consultar", consultar)
    monkeypatch.setattr(historial, "ENTRE_PEDIDOS", 0)
    monkeypatch.setattr(historial, "INTENTOS", (0, 0))
    return respuestas


def test_cada_barra_vale_al_terminar_y_sin_operaciones_sigue_el_ultimo_precio():
    dia = DIAS[0]
    ticks = historial.por_dia([barra(dia, "11:10", 100.0, 5, open=99.0, high=103.0, low=98.0), barra(dia, "11:15", None, 0), barra(dia, "11:20", 101.5, 7),
                               barra(dia, "17:00", 500.0, 9)])[dia]
    assert ticks[0] == [670 * 60, 9900, 0, None, None, None, None]
    assert ticks[1][:3] == [675 * 60, 10000, 5] and [p for _, p in ticks[1][6]] == [9800, 10300]
    assert ticks[2] == [680 * 60, 10000, 5, None, None, None, None]  # no operó: ni precio ni volumen nuevos
    assert ticks[3][:3] == [685 * 60, 10150, 12] and ticks[-1][:3] == [1020 * 60, 10150, 12]  # hasta las 17:00 y nada después


def test_al_agregar_una_empresa_se_pide_su_mes_y_queda_guardado(base, yahoo):  # noqa: F811
    empresas_sim.agregar(base, "acc1", "BMA")
    with base.connect() as c:
        assert historial.pendientes(c, AHORA.timestamp())[0] == "BMA"  # la recién agregada va primero
        assert historial.resumen(c, ["BMA"], AHORA)["BMA"]["status"] == "pendiente"
    assert historial.una(base, "BMA", AHORA)
    with base.connect() as c:
        assert "BMA" not in historial.pendientes(c, AHORA.timestamp())
        r = historial.resumen(c, ["BMA"], AHORA)["BMA"]
        assert (r["days"], r["expected"], r["coverage"], r["status"]) == (3, 3, 80, "ok")
        assert c.scalar(sa.select(sa.func.count()).select_from(market_daily).where(market_daily.c.symbol == "BMA")) == 168  # sin IOL, también los cierres
        curvas = historial.dias(c, "BMA", AHORA)
    assert [d["day"] for d in curvas] == DIAS[::-1] and curvas[0]["low"] == 99700 and curvas[0]["high"] == 107300
    assert curvas[0]["curve"][0][0] == 6 and curvas[0]["curve"][-1][0] == 78


def test_la_rueda_de_hoy_y_un_dia_en_otra_escala_no_se_guardan(base, yahoo):  # noqa: F811
    with base.begin() as c:
        c.execute(market_daily.insert(), [{"symbol": "GGAL", "day": DIAS[0], "close": 1_070_000, "volume": 1, "fetched": "2026-12-23"},
                                          {"symbol": "GGAL", "day": DIAS[1], "close": 107_000, "volume": 1, "fetched": "2026-12-23"}])
    assert historial.traer(base, "GGAL", datetime.fromisoformat(f"{DIAS[2]}T12:00:00-03:00")) == 1
    with base.connect() as c:
        assert c.scalars(sa.select(imported_days.c.day)).all() == [DIAS[1]]
        assert c.scalar(sa.select(sa.func.count()).select_from(market_daily).where(market_daily.c.symbol == "GGAL")) == 2


@pytest.mark.parametrize("falla,estado,insiste", [(historial.SinDatos("Yahoo no tiene BMA."), "sin_datos", False), (requests.ConnectionError(), "error", True)])
def test_si_yahoo_falla_la_empresa_se_sigue_igual_y_queda_el_aviso(base, yahoo, monkeypatch, falla, estado, insiste):  # noqa: F811
    yahoo["5m"] = falla
    empresas_sim.agregar(base, "acc1", "BMA")
    historial.una(base, "BMA", AHORA)
    with base.connect() as c:
        r = historial.resumen(c, ["BMA"], AHORA)["BMA"]
        assert r["status"] == estado and r["detail"] and r["days"] == 0
        assert "BMA" in [r["symbol"] for r in listas.leer(c, "acc1", "simulation")]
        assert "BMA" not in historial.pendientes(c, AHORA.timestamp() + 60)
        assert "BMA" not in historial.pendientes(c, AHORA.timestamp() + 3600)  # sin una simulación andando no insiste (decisión 270)
        monkeypatch.setattr(reposo, "simulando", lambda *_: True)
        assert ("BMA" in historial.pendientes(c, AHORA.timestamp() + 3600)) is insiste


def test_cada_dia_se_vuelve_a_traer_por_si_broker_estuvo_apagado(base, yahoo, monkeypatch):  # noqa: F811
    empresas_sim.agregar(base, "acc1", "BMA")
    historial.una(base, "BMA", AHORA)
    manana = datetime.combine(AHORA.date() + timedelta(days=1), datetime.min.time(), AHORA.tzinfo).timestamp()
    with base.connect() as c:
        assert "BMA" not in historial.pendientes(c, manana)  # es de la simulación y no hay ninguna andando (decisión 270)
        monkeypatch.setattr(reposo, "simulando", lambda *_: True)
        assert "BMA" not in historial.pendientes(c, manana - 1)
        assert "BMA" in historial.pendientes(c, manana)
    with base.begin() as c:
        listas.anotar(c, "acc1", "real", "KO", True)
        historial.pedir(c, "KO")
    historial.una(base, "KO", AHORA)
    monkeypatch.setattr(reposo, "simulando", lambda *_: False)
    with base.connect() as c:  # las de Real, a las 8:00
        assert "KO" not in historial.pendientes(c, manana + 7.9 * 3600) and "KO" in historial.pendientes(c, manana + 8 * 3600)


def test_una_falla_suelta_no_demora_a_la_empresa(base, yahoo, monkeypatch):  # noqa: F811
    bien, fallas = historial.consultar, [requests.ConnectionError()]
    def consultar(*a):
        if fallas:
            raise fallas.pop()
        return bien(*a)
    monkeypatch.setattr(historial, "consultar", consultar)
    assert historial.una(base, "BMA", AHORA)
    with base.connect() as c:
        assert historial.resumen(c, ["BMA"], AHORA)["BMA"]["status"] == "ok"


def test_volver_a_seguirla_enseguida_no_la_pide_otra_vez_y_actualizar_si(base, yahoo):  # noqa: F811
    with base.begin() as c:
        historial._anotar(c, "BMA", "ok", "", int(datetime.now(mercado.ZONA).timestamp()))
        historial.pedir(c, "BMA")
        assert c.scalar(sa.select(history_imports.c.status)) == "ok"
        historial.pedir(c, "BMA", siempre=True)
        assert c.scalar(sa.select(history_imports.c.status)) == "pendiente"


def test_si_el_dia_tambien_esta_en_iol_vale_iol_y_yahoo_completa_lo_que_falta(base, yahoo):  # noqa: F811
    grabar(base, DIAS[0])  # la rueda entera
    grabar(base, DIAS[1], desde=900)  # Broker se abrió a las 15:00
    for s in ("GGAL", "EDN"):
        historial.traer(base, s, AHORA)
    with base.connect() as c:
        propias = mercado.cotizaciones(c, "GGAL", f"{DIAS[1]} 23:59")
        juntas = mercado.guardadas(c, "GGAL", DIAS[1])
        assert mercado.guardadas(c, "GGAL", DIAS[0]) == mercado.cotizaciones(c, "GGAL", f"{DIAS[0]} 23:59")
        sin_volumen = [[{k: v for k, v in dict(f).items() if k != "volume"} for f in x if "yahoo" not in f] for x in (juntas, propias)]
        assert sin_volumen[0] == sin_volumen[1] and juntas[0]["second"] == 11 * 3600 and juntas[-1]["second"] == propias[-1]["second"]
        assert all(a["volume"] <= b["volume"] and a["second"] < b["second"] for a, b in pairwise(juntas))
        assert len({mercado.barra(f["second"]) for f in juntas}) == 85
        assert historial.barras_por_dia(c, ["GGAL"]) == {("GGAL", DIAS[0]): 91, ("GGAL", DIAS[1]): 85, ("GGAL", DIAS[2]): 73}
        assert dia_real.dias(c, "acc1", AHORA) == DIAS
        assert {d["day"]: d["coverage"] for d in dia_real.disponibles(c, "acc1", AHORA)}[DIAS[2]] == 80


def test_elder_tiene_su_historial_el_mismo_dia_que_se_agrega(base, yahoo):  # noqa: F811
    historial.traer(base, "GGAL", AHORA)
    with base.connect() as c:
        previas = velas.previas(mercado.ruedas_de(c, "GGAL", "2026-12-28", velas.RUEDAS))
    bloque = {"previas": previas, "precios": [107_000], "minimos": [], "maximos": []}
    assert len(velas.barras(bloque, "60min")) >= 14 and len(velas.barras(bloque, "10min")) >= 57


def test_un_dia_importado_se_simula_sin_ver_el_futuro_y_termina_a_las_17(base, yahoo):  # noqa: F811
    grabar(base, "2026-12-01", simbolos=["EDN"])  # carga también los cierres diarios
    historial.traer(base, "GGAL", AHORA)
    dia = DIAS[2]
    antes = ver(base, f"{dia} 10:50")["GGAL"]
    assert antes["stale"] and antes["preopen"]  # todavía no hay precio: no es una falla
    a = ver(base, f"{dia} 11:10")["GGAL"]
    assert a["prices"][-1] == 100_100 and max(a["prices"]) == 100_100 and not a["stale"] and a["missing"] == [0, 1, 2, 3, 4, 5]
    assert a["closes_at"] == 1020 and not a.get("ended")
    assert ver(base, f"{dia} 17:00")["GGAL"]["ended"]
    with base.connect() as c:
        data = dia_real.snapshot(c, "acc1", f"{dia} 17:30", empresas_sim.seguidas(c, "acc1"))
    assert data["alerts"] == ["Ese día hay precios hasta las 17:00 de GGAL."]


def test_lo_que_se_cierra_en_el_dia_se_cierra_antes_de_las_17():
    assert barras_restantes(f"{DIAS[0]}T16:40:00-03:00")[0] == 16
    with hasta_el_cierre({"closes_at": 1020}):
        assert barras_restantes(f"{DIAS[0]}T16:40:00-03:00")[0] == 4
    assert barras_restantes(f"{DIAS[0]}T16:40:00-03:00")[0] == 16


def test_en_una_rueda_que_cerro_antes_vale_la_ultima_operacion_de_todas():
    corta = mercado.como_filas(historial.por_dia(rueda(DIAS[0], hasta=48))[DIAS[0]])
    quieta = mercado.como_filas(historial.por_dia(rueda(DIAS[0], hasta=10))[DIAS[0]])
    normal = mercado.como_filas(historial.por_dia(rueda(DIAS[0]))[DIAS[0]])
    assert historial.ultimo_precio([corta, quieta]) == 15 * 60 and historial.ultimo_precio([quieta, normal]) == 17 * 60


def test_la_simulacion_recorre_un_dia_importado(base, yahoo, marcha):  # noqa: F811
    historial.traer(base, "GGAL", AHORA)
    run = empezar(base, DIAS[2], one_day=True)
    for s in range(5, 80, 5):
        avanzar(base, s)
    with base.connect() as c:
        cortes = dict(c.execute(sa.select(sim_cuts.c.stamp, sim_cuts.c.data).where(sim_cuts.c.run_id == run)).all())
    assert cortes[f"{DIAS[2]} 12:00"]["decisions"] and not cortes[f"{DIAS[2]} 17:10"]["decisions"] and f"{DIAS[2]} 18:00" in cortes


def comprar(db, run, dia):
    """3 GGAL a $ 2.000 en la apertura de ese día, que quedan en cartera."""
    with db.begin() as c:
        orden = c.execute(sim_orders.insert().values(run_id=run, account_id="acc1", symbol="GGAL", side="COMPRA", kind="INMEDIATA", qty=3, filled_qty=3, reserved=0,
                                                     state="EJECUTADA", created_stamp=f"{dia} 10:30", created_index=0, processed_index=0)).inserted_primary_key[0]
        c.execute(sim_fills.insert().values(run_id=run, order_id=orden, stamp=f"{dia} 10:30", bar=0, side="COMPRA", qty=3, price=200_000, fee=0))
        c.execute(sim_lots.insert().values(run_id=run, symbol="GGAL", qty=3, qty_remaining=3, cost_remaining=600_000, state="ABIERTO", order_id=orden,
                                           opened_stamp=f"{dia} 10:30"))


def test_desde_un_dia_sigue_hasta_el_ultimo_con_la_misma_cartera(base, yahoo, marcha):  # noqa: F811
    historial.traer(base, "GGAL", AHORA)
    run = empezar(base, DIAS[0])
    comprar(base, run, DIAS[0])  # algo comprado el primer día
    for s in range(60, 241, 60):
        avanzar(base, s)
    with base.connect() as c:
        cortes = c.execute(sa.select(sim_cuts.c.stamp, sim_cuts.c.data).where(sim_cuts.c.run_id == run).order_by(sim_cuts.c.stamp)).all()
        r = dict(simulation.active_run(c, "acc1"))
        assert simulation.dia_terminado(c, r) and simulation.al_reanudar(c, r, AHORA) is None  # se detuvo en el último
    cierres = {s[:10]: d for s, d in cortes if s.endswith("18:00")}
    assert sorted(cierres) == DIAS
    for d in cierres.values():
        ggal = next(a for a in d["assets"] if a["symbol"] == "GGAL")
        assert [(x["qty"], x["day"]) for x in ggal["lots"]] == [(3, DIAS[0])] and d["initial"] - d["cash"] == 600_000


def test_si_se_suma_un_dia_la_simulacion_terminada_continua_con_su_cartera(base, yahoo, marcha):  # noqa: F811
    historial.traer(base, "GGAL", AHORA)
    run = empezar(base, DIAS[2])
    comprar(base, run, DIAS[2])
    avanzar(base, 60)
    nuevo, tarde = "2026-12-24", AHORA.replace(day=24, hour=18, minute=5)
    with base.begin() as c:  # la rueda siguiente, grabada con IOL
        r = dict(simulation.active_run(c, "acc1"))
        assert simulation.dia_terminado(c, r) and simulation.al_reanudar(c, r, tarde) is None
        c.execute(market_ticks.insert(), [{"symbol": "GGAL", "day": nuevo, "second": (630 + 5 * i) * 60, "price": 107_000 + i, "volume": 100 * i} for i in range(91)])
        abierta = tarde.replace(hour=17)
        assert historial.dias(c, "GGAL", abierta)[0]["day"] == DIAS[2] and simulation.al_reanudar(c, r, abierta) is None
        assert historial.dias(c, "GGAL", tarde)[0]["day"] == nuevo and historial.resumen(c, ["GGAL"], tarde)["GGAL"]["days"] == 4
        hora = simulation.al_reanudar(c, r, tarde)
        assert hora.date().isoformat() == nuevo
        simulation.fijar_reloj(c, r, tarde, hora)
        c.execute(state.update().values(paused=False))
    for s in (30, 60):
        with base.begin() as c:
            simulation.advance(c, dict(simulation.active_run(c, "acc1")), tarde + timedelta(seconds=s))
    with base.connect() as c:
        data = c.scalar(sa.select(sim_cuts.c.data).where(sim_cuts.c.run_id == run, sim_cuts.c.stamp == f"{nuevo} 18:00"))
        assert simulation.dia_terminado(c, dict(simulation.active_run(c, "acc1")))
    assert [(x["qty"], x["day"]) for x in data["assets"][0]["lots"]] == [(3, DIAS[2])]


def test_despues_del_ultimo_dia_real_sigue_al_azar_con_la_misma_cartera(base, yahoo, marcha):  # noqa: F811
    historial.traer(base, "GGAL", AHORA)
    run = empezar(base, DIAS[2])
    comprar(base, run, DIAS[2])
    avanzar(base, 60)
    with base.begin() as c:
        r = dict(simulation.active_run(c, "acc1"))
        simulation.fijar_reloj(c, r, AHORA, simulation.seguir_al_azar(c, r, AHORA))
        c.execute(state.update().values(paused=False))
    for s in range(20, 181, 20):
        avanzar(base, s)
    with base.connect() as c:
        r = dict(simulation.active_run(c, "acc1"))
        cortes = dict(c.execute(sa.select(sim_cuts.c.stamp, sim_cuts.c.data).where(sim_cuts.c.run_id == run)).all())
        dias = simulation.dias_recorridos(c, r, DIAS[2], "2026-12-28")
        otra_vez = simulation.datos_del_corte(c, r, "2026-12-24 12:00")["assets"][0]
        assert precios_inventados(c, "simulacion", run, "2026-12-24T12:00") and not precios_inventados(c, "simulacion", run, f"{DIAS[2]}T12:00")
    assert r["random_from"] == "2026-12-24" and dias == [DIAS[2], "2026-12-24", "2026-12-25", "2026-12-28"]
    real, azar = cortes[f"{DIAS[2]} 18:00"], cortes["2026-12-24 18:00"]
    assert r["real_result"] == real["assets"][0]["prices"][-1] * 3 - 600_000
    antes, a = real["assets"][0], azar["assets"][0]
    assert [(x["qty"], x["day"]) for x in a["lots"]] == [(3, DIAS[2])] and azar["initial"] == real["initial"]
    assert abs(a["prices"][0] / antes["prices"][-1] - 1) < 0.06 and len(set(a["prices"])) > 50 and len(a["prices"]) == 91 and not a["missing"]
    assert a["annual_dates"][-1] == DIAS[2] and a["annual"][-2] == antes["prices"][-1]
    assert 0.2 < sum(a["volume"]) / sum(antes["volume"]) < 12 and all(v >= 0 for v in a["volume"])
    assert otra_vez["prices"] == a["prices"][:len(otra_vez["prices"])]  # con el mismo número, los mismos precios
    assert "2026-12-25 18:00" in cortes  # y no se detiene al terminar ese día


def test_sigue_al_azar_sin_preguntar_si_se_pidio(base, yahoo, marcha):  # noqa: F811
    historial.traer(base, "GGAL", AHORA)
    run = empezar(base, DIAS[1], then_random=True)
    for s in range(20, 261, 20):
        avanzar(base, s)
    with base.connect() as c:
        r = dict(simulation.active_run(c, "acc1"))
        dias = sorted({x[:10] for x in c.scalars(sa.select(sim_cuts.c.stamp).where(sim_cuts.c.run_id == run))})
        assert not c.scalar(sa.select(state.c.paused).where(state.c.account_id == "acc1"))
    assert dias[:4] == [DIAS[1], DIAS[2], "2026-12-24", "2026-12-25"] and r["random_from"] == "2026-12-24" and r["real_result"] == 0


def test_el_panel_ve_los_dias_y_los_puede_pedir_de_nuevo(api, db, yahoo):
    login(api)
    assert api.get("/api/companies?mode=simulation").json()["history"]["GGAL"]["status"] == "pendiente"
    historial.una(db, "GGAL", datetime.now(mercado.ZONA))
    with db.begin() as c:
        c.execute(imported_days.update().values(day=(datetime.now(mercado.ZONA) - timedelta(days=1)).date().isoformat()).where(imported_days.c.day == DIAS[2]))
    d = api.get("/api/companies/history?symbol=GGAL").json()
    assert d["symbol"] == "GGAL" and d["status"] == "ok" and d["items"][0]["coverage"] == 80 and d["items"][0]["curve"]
    assert api.post("/api/companies/history", json={"symbol": "GGAL"}).json()["status"] == "pendiente"
    assert api.post("/api/companies/history", json={"symbol": "ZZZ"}).status_code == 400
    assert api.get("/api/companies/history?symbol=../x").status_code == 400


def test_la_consola_dice_por_que_fallo_yahoo():
    """Decisión 231: «SSLError» solo no decía si era un certificado o un bloqueo."""
    grupo = MaxRetryError(None, "/v8", ssl.SSLCertVerificationError(1, "unable to get local issuer certificate"))
    assert "unable to get local issuer certificate" in historial._motivo(requests.exceptions.SSLError(grupo))
    assert historial._motivo(requests.ConnectionError()) == "ConnectionError"
    respuesta = requests.Response()
    respuesta.status_code, respuesta._content = 429, b"Too Many Requests"
    respuesta.headers["Server"] = "ATS"
    assert historial._motivo(requests.HTTPError("no", response=respuesta)) == "429, servidor ATS"
    filtro = requests.Response()
    filtro.status_code, filtro._content = 503, b"<html><TITLE>\n Acceso  bloqueado </TITLE></html>"
    assert historial._motivo(requests.HTTPError("no", response=filtro)) == "503, servidor sin nombre, página «Acceso bloqueado»"
