"""Decisión 268: cada día real con el detalle más fino que dé Yahoo. Las pruebas no salen a internet."""

import sqlite3
from datetime import datetime, time, timedelta

import pytest
import requests
import sqlalchemy as sa
from test_dia_real import AHORA, avanzar, empezar, grabar, marcha  # noqa: F401
from test_historial import DIAS, barra, yahoo  # noqa: F401
from test_iol import base  # noqa: F401

from backend import dia_real, empresas_sim, historial, simulation, strategies
from backend.iol import mercado
from backend.store import imported_days, market_ticks, sim_cuts
from scripts import recargar_dias


def fina(dia, paso, sin=(), precio=lambda m: 1000 + m / 5):
    """Las barras de `paso` minutos de una rueda de Yahoo, sin las de esos minutos (contados desde las 11:00)."""
    return [barra(dia, f"{11 + m // 60}:{m % 60:02d}", precio(m), 20) for m in range(0, 360, paso) if m not in sin]


def pasos(db, simbolo="GGAL"):
    with db.connect() as c:
        return dict(c.execute(sa.select(imported_days.c.day, imported_days.c.step).where(imported_days.c.symbol == simbolo)).all())


def elegir(db, autor):
    plazo = next(p["id"] for s in strategies.available() if s["id"] == autor for p in s["plazos"] if p["disponible"])
    try:
        strategies.activate(db, "acc1", autor, plazo)
    except FileExistsError:
        pass


@pytest.fixture
def lenta(monkeypatch):
    """Sin esperas, y anota los pedidos."""
    monkeypatch.setattr(recargar_dias, "ESPERAS", (0,))
    monkeypatch.setattr(historial, "PAUSA", 0)
    pedidos, bien = [], historial.consultar

    def consultar(simbolo, intervalo, rango):
        pedidos.append(intervalo)
        return bien(simbolo, intervalo, rango)
    monkeypatch.setattr(historial, "consultar", consultar)
    return pedidos


def test_cada_dia_queda_con_el_detalle_mas_fino(base, yahoo, lenta):  # noqa: F811
    yahoo["1m"], yahoo["2m"] = fina(DIAS[2], 1), fina(DIAS[1], 2) + fina(DIAS[2], 2)
    historial.traer(base, "GGAL", AHORA)
    assert pasos(base) == {DIAS[0]: 5, DIAS[1]: 2, DIAS[2]: 1}
    with base.connect() as c:
        ticks = c.scalar(sa.select(imported_days.c.ticks).where(imported_days.c.day == DIAS[2]))
        assert len(ticks) == 361 and ticks[-1][0] == 17 * 3600 and ticks[1][0] == 11 * 3600 + 60
        assert {n for (_, d), n in historial.barras_por_dia(c, ["GGAL"]).items()} == {73}  # el mismo horario, con cualquier detalle


def test_lo_que_ya_esta_fino_no_se_pide_ni_se_pisa(base, yahoo, lenta):  # noqa: F811
    yahoo["1m"] = [f for d in DIAS for f in fina(d, 1)]
    historial.traer(base, "GGAL", AHORA)
    lenta.clear()
    yahoo["1m"] = []
    historial.traer(base, "GGAL", AHORA + timedelta(days=1))
    assert lenta == ["5m"] and set(pasos(base).values()) == {1}


def test_un_dia_traido_a_media_rueda_se_vuelve_a_pedir(base, yahoo, lenta):  # noqa: F811
    with base.begin() as c:
        c.execute(imported_days.insert().values(symbol="GGAL", day=DIAS[2], bars=1, ticks=[[39600, 1, 0]], step=1,
                                                fetched_at=int(datetime.fromisoformat(f"{DIAS[2]}T14:00:00-03:00").timestamp())))
    yahoo["1m"] = fina(DIAS[2], 1)
    historial.traer(base, "GGAL", AHORA)
    with base.connect() as c:
        assert len(c.scalar(sa.select(imported_days.c.ticks).where(imported_days.c.day == DIAS[2]))) == 361


def test_a_la_barra_que_falta_en_el_detalle_la_cubre_la_de_5_y_si_faltan_muchas_queda_cada_5(base, yahoo, lenta):  # noqa: F811
    yahoo["1m"] = fina(DIAS[1], 1, sin=range(60, 65)) + fina(DIAS[2], 1, sin=set(range(60, 180)))
    historial.traer(base, "GGAL", AHORA)
    assert pasos(base) == {DIAS[0]: 5, DIAS[1]: 1, DIAS[2]: 5}
    with base.connect() as c:
        ticks = {t[0]: t for t in c.scalar(sa.select(imported_days.c.ticks).where(imported_days.c.day == DIAS[1]))}
    # la de 12:00 a 12:05 no tiene minutos: su cierre se conoce recién a las 12:05
    assert ticks[12 * 3600 + 240][1] == ticks[12 * 3600][1] and ticks[12 * 3600 + 300][1] == 101_200


def test_si_yahoo_se_corta_queda_lo_que_llego_y_despues_pide_el_resto(base, yahoo, lenta):  # noqa: F811
    yahoo["1m"] = requests.ConnectionError()
    assert "dejó de responder" in recargar_dias.una(base, "GGAL")
    assert set(pasos(base).values()) == {5}
    yahoo["1m"] = [f for d in DIAS for f in fina(d, 1)]
    historial.traer(base, "GGAL", AHORA)
    assert set(pasos(base).values()) == {1}


def test_recargar_sin_yahoo_no_cambia_nada_y_con_yahoo_copia_antes(base, yahoo, lenta, tmp_path, capsys):  # noqa: F811
    empresas_sim.agregar(base, "acc1", "BMA")
    bien, yahoo["1d"] = yahoo["1d"], requests.ConnectionError()
    with pytest.raises(SystemExit, match="No se cambió nada"):
        recargar_dias.recargar(base, ["GGAL"])
    assert pasos(base) == {} and not list(tmp_path.glob("*antes-de-recargar*"))
    yahoo["1d"], yahoo["1m"] = bien, [f for d in DIAS for f in fina(d, 1)]
    grabar(base, DIAS[1], desde=900)
    with base.connect() as c:
        grabadas = c.execute(sa.select(market_ticks)).all()
    assert recargar_dias.recargar(base, ["GGAL"]) == {}
    with base.connect() as c:
        assert c.execute(sa.select(market_ticks)).all() == grabadas
    [copia] = tmp_path.glob("*antes-de-recargar*")
    with sqlite3.connect(copia) as c:
        assert c.execute("select count(*) from broker_market_ticks").fetchone()[0] == len(grabadas)
        assert c.execute("select count(*) from broker_imported_days").fetchone()[0] == 0
    assert "2 cada 1 min, 1 grabados por Broker y completados" in capsys.readouterr().out


def test_en_un_hueco_el_volumen_es_el_de_yahoo():
    propias = mercado.como_filas([[12 * 3600, 1000, 500], [13 * 3600, 1010, 530]])
    traidas = [f | {"yahoo": True} for f in mercado.como_filas([[12 * 3600 + 60 * k, 1000 + k, 100 + 10 * k] for k in range(121)])]
    juntas = mercado.completar(propias, traidas)
    hueco = [f["volume"] for f in juntas if 12 * 3600 < f["second"] < 13 * 3600]
    assert hueco[0] == 510 and hueco[-1] == 500 + 10 * 55  # todo lo que Yahoo vio operar, aunque IOL informe menos después (decisión 278)
    sin_volumen = [{k: v for k, v in f.items() if k != "volume"} for f in juntas if "yahoo" not in f]
    assert sin_volumen == [{k: v for k, v in f.items() if k != "volume"} for f in propias]
    assert juntas[-1]["volume"] > hueco[-1]
    otra = [f | {"price": f["price"] * 10} for f in traidas]
    assert mercado.completar(propias, otra) == propias


@pytest.mark.parametrize("autor,detalles,cada", [("elder", (1, 1), 2), ("aziz", (1, 1), 1), ("aziz", (1, 2), 2), ("elder", (1, 5), 5), ("murphy", (1, 1), 10)])
def test_cada_autor_opera_a_su_ritmo_y_nunca_mas_rapido_que_los_precios(base, yahoo, autor, detalles, cada):  # noqa: F811
    elegir(base, autor)
    for s, paso in zip(("GGAL", "EDN"), detalles, strict=True):
        yahoo["1m"], yahoo["2m"] = fina(DIAS[2], 1) if paso == 1 else [], fina(DIAS[2], 2) if paso <= 2 else []
        historial.traer(base, s, AHORA)
    run = {"account_id": "acc1", "replay": 1, "random_from": None}
    with base.connect() as c:
        assert dia_real.detalle(c, "acc1", DIAS[2]) == max(detalles)
        assert simulation.cada(c, run, DIAS[2]) == cada
        assert simulation.cada(c, run, DIAS[0]) == max(5, cada)  # ese día vino cada 5
        assert simulation.cada(c, {**run, "random_from": DIAS[1]}, DIAS[2]) == max(5, cada)  # inventado
        assert simulation.cada(c, {**run, "replay": 0}, DIAS[2]) == max(5, cada)


def test_en_cada_minuto_se_ve_solo_lo_que_se_sabia(base, yahoo):  # noqa: F811
    yahoo["1m"] = fina(DIAS[2], 1, precio=lambda m: 1000 + m / 10)
    grabar(base, "2026-12-01", simbolos=["EDN"])
    historial.traer(base, "GGAL", AHORA)
    with base.connect() as c:
        empresas = [e for e in empresas_sim.seguidas(c, "acc1") if e[0] == "GGAL"]
        for hora, ultimo in (("12:01", 100_610), ("12:03", 100_630), ("12:05", 100_650)):
            [a] = dia_real.snapshot(c, "acc1", f"{DIAS[2]} {hora}", empresas, fino=True)["assets"]
            assert a["minutes"]["prices"][-1] == ultimo and max(a["prices"]) <= ultimo and not a["stale"]
            assert max(p for _, p in a["curve"]) <= ultimo
        [a] = dia_real.snapshot(c, "acc1", f"{DIAS[2]} 10:41", empresas, fino=True)["assets"]
        assert a["preopen"] and "minutes" not in a


def test_simular_un_dia_de_1_minuto_con_elder_decide_cada_2(base, yahoo, marcha):  # noqa: F811
    elegir(base, "elder")
    grabar(base, "2026-12-01", simbolos=["EDN"])
    yahoo["1m"] = [f for d in DIAS for f in fina(d, 1)]
    for s in ("GGAL", "EDN"):
        historial.traer(base, s, AHORA)
    run_id = empezar(base, DIAS[2], hora=time(11, 0), speed=60)
    avanzar(base, 20 * 60 // 60)
    with base.connect() as c:
        cortes = c.scalars(sa.select(sim_cuts.c.stamp).where(sim_cuts.c.run_id == run_id).order_by(sim_cuts.c.stamp)).all()
    assert [s[11:] for s in cortes][-4:] == ["11:14", "11:16", "11:18", "11:20"]
