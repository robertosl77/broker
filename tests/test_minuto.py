"""Decisión 261: con precios reales se decide y se cumple minuto a minuto, sin tocar las barras de 5 ni mirar el futuro."""

import pytest
import sqlalchemy as sa
from test_alertas_datos import ver
from test_broker import api, db, login  # noqa: F401
from test_elder import CONFIG
from test_iol import CLAVE, DIA, art, base, elegir, iol, jornada_hasta  # noqa: F401
from test_vivo import cotizar

from backend import settings, store, strategies
from backend.intermediario import simulado
from backend.iol import cuentas, jornada, mercado
from backend.nivel3 import salidas
from backend.simulation_inputs import datos_nivel1
from backend.store import sim_cuts, sim_runs


def fila(hora, precio, volumen):
    return {"second": mercado.segundo(art(hora)), "price": precio, "volume": volumen, "open_price": None, "high_price": None, "low_price": None, "path": None}


def test_cada_minuto_tiene_lo_suyo_y_uno_sin_precio_queda_vacio():
    m = mercado.minutos_de([fila("10:30:30", 1000, 50), fila("10:31:50", 1010, 80), fila("10:34:10", 990, 100)],
                           [(mercado.segundo(art("10:31:20")), 1030)], 4)
    # el minuto de las 10:31 llega hasta las 10:32:00, que es cuando se decide con él
    assert m["prices"] == [1000, 1010, None, None, 990] and m["highs"][1] == 1030 and m["lows"][1] == 1010
    assert m["volume"] == [50, 30, 0, 0, 7]  # lo de un hueco se reparte: no se junta en el minuto en que volvió el precio


def test_en_un_corte_entre_dos_barras_las_barras_no_cambian_y_no_se_ve_el_futuro(base):  # noqa: F811
    with base.begin() as c:
        c.execute(store.market_daily.insert(), [{"symbol": "GGAL", "day": f"2026-12-{d}", "close": 1000 + d, "volume": 900, "fetched": "2026-12-21"} for d in range(14, 22)])
        for n in range(30, 50):
            cotizar(c, f"10:{n}:30", 1000 + n, 100 * n)
        justo, medio = (next(a for a in mercado.snapshot(c, f"{DIA} {h}", fino=True)["assets"] if a["symbol"] == "GGAL") for h in ("10:40", "10:43"))
        grueso = next(a for a in mercado.snapshot(c, f"{DIA} 10:43")["assets"] if a["symbol"] == "GGAL")
    assert medio["prices"] == justo["prices"] == grueso["prices"] and medio["volume"] == justo["volume"]
    assert "last" not in justo and medio["last"] == 1043 and max(p for p in medio["minutes"]["prices"] if p) == 1043
    datos = datos_nivel1(medio, f"{DIA} 10:43")
    assert datos["ultimo"]["precio"] == 1043 and datos["intradiaria"]["barras"][-1]["t"][11:16] == "10:40"


@pytest.fixture
def cuenta(base):  # noqa: F811
    with base.begin() as c:
        c.execute(sim_runs.insert().values(id="r", account_id="acc1", real_anchor=0, virtual_anchor=0))
    return base


def empresa(precios, volumen=1000):
    n = len(precios)
    barras = precios[::5]
    return {"symbol": "X", "prices": barras, "volume": [volumen * 5] * len(barras),
            "minutes": {"prices": precios, "lows": precios, "highs": precios, "volume": [volumen] * n, "unseen": [None] * n}}


def orden(c, limite, cantidad=1, hora="10:32"):
    return simulado.enviar(c, "acc1", "r", {"symbol": "X", "side": "COMPRA", "kind": "PROGRAMADA", "limit_price": limite, "qty": cantidad,
                                            "stamp": f"{DIA} {hora}", "precio_referencia": limite, "stop": None}, CONFIG)


def cumplidas(c):
    return [tuple(x) for x in c.execute(sa.select(store.sim_fills.c.stamp, store.sim_fills.c.price, store.sim_fills.c.qty).order_by(store.sim_fills.c.id))]


def test_la_orden_se_cumple_en_el_minuto_en_que_el_precio_llega(cuenta):
    # a las 10:31 el precio ya había tocado 980, pero la orden salió a las 10:32: no cuenta
    precios = [1000, 980, 1000, 1000, 1000, 1000, 1000, 980, 1000]
    with cuenta.begin() as c:
        orden(c, 985)
        for n in (3, 5, 6):
            simulado.procesar(c, "acc1", "r", f"{DIA} 10:{30 + n}", {"X": empresa(precios[:n + 1])}, CONFIG)
        assert cumplidas(c) == []
        simulado.procesar(c, "acc1", "r", f"{DIA} 10:37", {"X": empresa(precios[:8])}, CONFIG)
        simulado.procesar(c, "acc1", "r", f"{DIA} 10:38", {"X": empresa(precios)}, CONFIG)
        assert cumplidas(c) == [(f"{DIA} 10:37", 985, 1)]


def test_mirar_mas_seguido_no_consigue_mas_volumen(cuenta):
    precios = [1000] * 11  # 10 por minuto y se puede tomar el 10 %: 5 en una barra entera de 50
    config = CONFIG | {"simulador.participacion_volumen_pct": 10}
    with cuenta.begin() as c:
        orden(c, 1000, 100, "10:30")
        for n in range(1, 11):
            simulado.procesar(c, "acc1", "r", f"{DIA} 10:{30 + n}", {"X": empresa(precios[:n + 1], 10)}, config)
        assert sum(q for *_, q in cumplidas(c)) == 10  # dos barras


def test_el_stop_de_aziz_sigue_siendo_el_cierre_de_una_barra():
    lote = {"stop": 1000, "abierto": f"{DIA} 10:36"}

    def datos(hora, barras):
        return {"ultimo": {"hora": f"{DIA}T{hora}:00-03:00"}, "intradiaria": {"barras": [{"t": f"{DIA}T{h}:00-03:00", "c": p} for h, p in barras]}}
    assert salidas._cierre_de_barra(lote, 990, datos("10:43", [("10:40", 1010)])) == 1010  # el minuto suelto no alcanza
    assert salidas._cierre_de_barra(lote, 990, datos("10:45", [("10:45", 990)])) == 990
    assert salidas._cierre_de_barra(lote, 990, datos("10:38", [("10:35", 1010)])) is None  # esa barra terminó antes de comprar


def test_en_real_cada_minuto_y_lo_acumulado_queda_solo_en_el_ultimo_corte(base, iol):  # noqa: F811
    elegir(base, "elder")
    cuentas.conectar(base, "acc1", "usuario", CLAVE, art("10:00:00"))
    hechos = jornada_hasta(iol, base, "10:47:05")
    assert hechos == [f"{DIA} 10:{m}" for m in range(30, 47, 2)]
    with base.connect() as c:
        vistas = c.scalars(sa.select(sim_cuts.c.data).order_by(sim_cuts.c.stamp)).all()
        tenencias = sum(u.endswith("/positions") for _, u in iol.pedidos)
        assert jornada.rueda(c, "acc1")
    assert not any("dayDecisions" in v or "dayProjections" in v for v in vistas[:-1])
    assert [x["stamp"] for x in vistas[-1]["dayCuts"]] == [h[11:] for h in hechos]
    assert not any("minutes" in a for v in vistas for a in v["assets"])
    assert vistas[-1]["dayConfig"][0]["values"]["ritmo_efectivo"] == 2 and vistas[-1]["dayConfig"][0]["values"]["ritmo_ordenes_efectivo"] == 1
    assert tenencias < len(hechos)  # las tenencias no se piden en cada corte


def test_avisa_si_los_precios_llegan_mas_lento_de_lo_que_pide_el_autor(base):  # noqa: F811
    settings.save(base, "acc1", "nivel4.frecuencia_datos_iol", "5", lambda *_: True)
    with base.connect() as c:
        assert ver(c, "real") == []  # Murphy no pide una
    strategies.activate(base, "acc1", "elder")
    with base.connect() as c:
        aviso, = ver(c, "real")
        assert aviso["source"] == "Precios" and "cada 2 minutos" in aviso["text"] and "cada 5 minutos" in aviso["text"]
        assert ver(c) == []  # en Simulación los precios vienen de a 5: no hay nada que cambiar
