"""Decisión 309: no se compra si, llegando al máximo previsto para hoy, la venta no cubre las dos comisiones."""

import pytest
from test_compra_encarecida import comprar, resultado
from test_intermediario import RUN, cfg, ctx, hora  # noqa: F401

from backend import costos
from backend.intermediario import simulado as sim
from backend.nivel4 import autorizador, controles, limites

CONFIG = {"nivel3.comision_compra_pct": 0.6655, "nivel3.comision_venta_pct": 0.6655, "nivel3.comision_venta_intradia_pct": 0.0605,
          "nivel3.cantidad_maxima_compra": 100}
# AVGO y QCOM, 18/12/2026: precio de la orden, cantidad y el máximo previsto que se veía en pantalla
CASOS = [(1_751_001, 10, 1_759_731), (1_746_001, 10, 1_754_505), (1_747_001, 10, 1_754_656), (1_744_001, 10, 1_750_975),
         (2_694_001, 6, 2_708_109), (2_688_001, 6, 2_704_139)]


def contexto(objetivo, **mas):
    return {"objetivo": objetivo, "saldo": 10**9, "lotes": [], "dia": "2026-12-18", **mas}


def controlar(precio, cantidad, objetivo, **mas):
    return controles.controlar({"accion": "COMPRAR", "precio": precio, "cantidad": cantidad}, contexto(objetivo, **mas), CONFIG)


@pytest.mark.parametrize(("precio", "cantidad", "maximo"), CASOS)
def test_las_compras_de_avgo_y_qcom_ya_no_salen(precio, cantidad, maximo):
    r = controlar(precio, cantidad, maximo)
    assert r["validacion"] == "VETADA" and r["vetos"][0]["codigo"] == limites.NO_CUBRE and r["calculos"]["neto_esperado"] < 0


def test_cuenta_las_dos_comisiones_y_la_de_vender_en_el_dia():
    r = controlar(1_000_000, 1, 1_010_000)
    assert r["validacion"] == "APROBADA" and r["calculos"]["neto_esperado"] == 10_000 - 6655 - 611


def test_el_precio_maximo_es_el_ultimo_que_deja_ganancia():
    maximo = controlar(1_000_000, 7, 1_010_000)["calculos"]["precio_maximo"]
    assert costos.neto_compra(maximo, 7, 1_010_000, CONFIG, "2026-12-18")[0] > 0 >= costos.neto_compra(maximo + 1, 7, 1_010_000, CONFIG, "2026-12-18")[0]
    assert controlar(maximo, 7, 1_010_000)["validacion"] == "APROBADA" and controlar(maximo + 1, 7, 1_010_000)["validacion"] == "VETADA"


def test_sin_maximo_previsto_o_con_ganancia_propia_no_se_frena():
    assert controlar(1_000_000, 1, None)["validacion"] == "APROBADA"
    assert controlar(1_000_000, 1, 1_000_000, delta_por_unidad=5000)["validacion"] == "APROBADA"


def revisar(accion, limite, objetivo, nuevo=None, tipo="AL_SUBIR"):
    base = {}
    orden = {"id": 1, "lado": "COMPRA", "tipo": tipo, "cantidad": 6, "limite": limite}
    autorizador._revisar(base, {"accion": accion, "motivo": "x", "precio": nuevo, "cantidad": 6}, contexto(objetivo), CONFIG, orden)
    return base["accion"]


def test_la_orden_que_espera_se_cancela_si_deja_de_cubrir():
    assert revisar("MANTENER", 2_694_001, 2_708_109) == "CANCELAR"
    assert revisar("MODIFICAR", 2_694_001, 2_704_139, 2_688_001) == "CANCELAR"
    assert revisar("MANTENER", 2_694_001, 2_740_000) == "MANTENER"
    assert revisar("MODIFICAR", 2_694_001, 2_715_000, 2_688_001) == "MODIFICAR"
    assert revisar("MODIFICAR", 2_688_001, 2_710_000, 2_699_000) == "MANTENER"  # subirla no conviene, pero como está cubre
    assert revisar("MANTENER", None, 2_600_000, tipo="INMEDIATA") == "MANTENER"


@pytest.mark.parametrize(("techo", "estado"), [(1010, "CANCELADA"), (1020, "EJECUTADA"), (None, "EJECUTADA")])
def test_al_ejecutar_no_se_paga_un_precio_que_ya_no_cubre(ctx, techo, estado):  # noqa: F811
    with ctx.begin() as c:
        config = cfg(c, **{"simulador.capital_inicial": 300_000_000, "simulador.participacion_volumen_pct": 100})
        orden = comprar(c, config, limite=1001, referencia=1000, qty=5, techo=techo)
        sim.procesar(c, "acc1", RUN, hora(1), {"AAA": {"prices": [1000, 1020], "highs": [1000, 1020], "lows": [1000, 1020], "volume": [100, 100]}}, config)
        o, hechas = resultado(c, orden)
        assert o["state"] == estado and bool(hechas) == (estado == "EJECUTADA")
        assert ("ya no cubre las comisiones" in (o["cancel_reason"] or "")) == (estado == "CANCELADA")
