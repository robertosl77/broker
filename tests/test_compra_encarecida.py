"""Decisión 298: una compra se cancela si el precio pasa el máximo del nivel 4 sobre el que tenía al decidirse."""

import pytest
import sqlalchemy as sa
from test_intermediario import RUN, cfg, ctx, hora  # noqa: F401
from test_minuto import empresa

from backend import central_log, settings
from backend.intermediario import simulado as sim
from backend.iol import porcion
from backend.nivel4 import limites
from backend.store import sim_fills, sim_lots, sim_orders

CLAVE = limites.CLAVE_SUBA
# GEV del 02/12/2026, barras desde las 11:40: programada a $ 7.640,01, saltó a $ 7.845 y después a $ 7.860
GEV = {"prices": [764_000, 764_000, 784_500, 786_000], "highs": [767_000, 764_000, 784_500, 793_000], "volume": [16, 0, 4, 670]}


def comprar(c, config, limite=764_001, qty=24, kind=sim.AL_SUBIR, referencia=764_000, techo=None):
    return sim.enviar(c, "acc1", RUN, {"symbol": "AAA", "side": "COMPRA", "kind": kind, "limit_price": limite, "qty": qty, "lot_id": None,
                                       "decision_id": None, "stamp": hora(0), "precio_referencia": referencia, "techo": techo}, config)


def resultado(c, orden):
    o = c.execute(sa.select(sim_orders).where(sim_orders.c.id == orden)).mappings().one()
    return o, [tuple(x) for x in c.execute(sa.select(sim_fills.c.qty, sim_fills.c.price).where(sim_fills.c.order_id == orden).order_by(sim_fills.c.id))]


def config_de(c, maximo):
    return cfg(c, **{CLAVE: maximo, "simulador.capital_inicial": 300_000_000, "simulador.participacion_volumen_pct": 100})


@pytest.mark.parametrize(("maximo", "compras"), [(1, []), (2.5, []), (2.7, [(4, 784_500)]), (5, [(4, 784_500), (20, 786_000)]),
                                                 (None, [(4, 784_500), (20, 786_000)])])
def test_el_caso_de_gev(ctx, maximo, compras):  # noqa: F811
    with ctx.begin() as c:
        config = config_de(c, maximo)
        orden = comprar(c, config)
        sim.procesar(c, "acc1", RUN, hora(3), {"AAA": GEV}, config)
        o, hechas = resultado(c, orden)
        assert hechas == compras
        if sum(q for q, _ in compras) == 24:
            assert o["state"] == "EJECUTADA" and o["cancel_reason"] is None
            return
        assert o["state"] == "CANCELADA" and sim.saldo(c, RUN, config)[1] == 0  # la plata reservada vuelve
        assert sum(c.scalars(sa.select(sim_lots.c.qty_remaining)).all()) == sum(q for q, _ in compras)  # lo ya comprado queda
        assert [e["result"] for e in central_log.query(c, "acc1", kind="ORDEN")] == ["CANCELADA"]


def test_la_cancelacion_dice_cuanto_subio_y_el_maximo(ctx):  # noqa: F811
    with ctx.begin() as c:
        config = config_de(c, 1)
        orden = comprar(c, config)
        sim.procesar(c, "acc1", RUN, hora(3), {"AAA": GEV}, config)
        motivo = resultado(c, orden)[0]["cancel_reason"]
    assert motivo == "10:40: El precio subió de $ 7.640,01 a $ 7.845,00 (2,68 % más) y tu máximo es 1 %"
    assert porcion._cancelada({"state": "CANCELADA", "cancelled": motivo, "at": "10:30", "side": "Compra"}, [], []) == "Se canceló a las " + motivo


def test_justo_en_el_maximo_se_compra_y_con_cero_no_se_paga_de_mas():
    assert limites.compra_encarecida(10_500, 10_000, {CLAVE: 5}) is None and limites.compra_encarecida(10_501, 10_000, {CLAVE: 5})
    assert limites.compra_encarecida(10_000, 10_000, {CLAVE: 0}) is None and limites.compra_encarecida(10_001, 10_000, {CLAVE: 0})
    assert limites.compra_encarecida(99_999, 10_000, {}) is None


@pytest.mark.parametrize("volumen", [1000, 0])
def test_la_inmediata_se_mide_contra_el_precio_visto_aunque_no_haya_volumen(ctx, volumen):  # noqa: F811
    with ctx.begin() as c:
        config = config_de(c, 5)
        orden = comprar(c, config, limite=None, kind="INMEDIATA", referencia=1000)
        sim.procesar(c, "acc1", RUN, hora(1), {"AAA": {"prices": [1000, 1060], "volume": [volumen, volumen]}}, config)
        o, hechas = resultado(c, orden)
        assert o["state"] == "CANCELADA" and hechas == []


def test_la_programada_que_espera_una_baja_no_se_cancela(ctx):  # noqa: F811
    with ctx.begin() as c:
        config = config_de(c, 1)
        orden = comprar(c, config, limite=900, kind="PROGRAMADA", referencia=1000)
        sim.procesar(c, "acc1", RUN, hora(1), {"AAA": {"prices": [1000, 1100], "volume": [100, 100]}}, config)
        assert resultado(c, orden)[0]["state"] == "PENDIENTE"
        sim.procesar(c, "acc1", RUN, hora(2), {"AAA": {"prices": [1000, 1100, 890], "volume": [100, 100, 100]}}, config)
        assert resultado(c, orden)[1] == [(24, 900)]


def test_minuto_a_minuto_tambien_y_no_vuelve_a_comprar_con_esa_orden(ctx):  # noqa: F811
    with ctx.begin() as c:
        config = config_de(c, 1)
        orden = comprar(c, config, limite=1001, referencia=1000)
        precios = [1000, 1000, 1050, 1001, 1001, 1001]
        sim.procesar(c, "acc1", RUN, hora(1), {"AAA": empresa(precios) | {"symbol": "AAA"}}, config)
        o, hechas = resultado(c, orden)
        assert o["state"] == "CANCELADA" and hechas == [] and o["cancel_reason"].startswith("10:32")


def test_es_una_preferencia_de_cada_cuenta_y_arranca_en_5():
    assert settings.BY_KEY[CLAVE][4] == 5 and settings.scope(CLAVE) == "usuario"
