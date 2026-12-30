"""El máximo de plata por empresa, en partes iguales (decisión 207). Datos ficticios."""

from test_intermediario import RUN, cfg, ctx, orden, procesar  # noqa: F401

from backend import cycle, scenario, strategies
from backend.intermediario import simulado as sim
from backend.nivel4 import controles

CONFIG = {"nivel3.cantidad_maxima_compra": 50, "nivel3.comision_compra_pct": 1.0, "nivel3.comision_venta_pct": 1.0}


def comprar(tope, precio=1000, cantidad=50, saldo=10_000_000):
    propuesta = {"accion": "COMPRAR", "precio": precio, "cantidad": cantidad, "lote": None}
    return controles.controlar(propuesta, {"saldo": saldo, "lotes": [], "tope": tope}, CONFIG)


def test_la_compra_se_achica_a_lo_que_le_queda_a_la_empresa():
    r = comprar((20_300, 0))
    assert (r["validacion"], r["cantidad_validada"]) == ("AJUSTADA", 20)  # con la comisión: 20 x 1.010 = 20.200
    assert r["calculos"]["ajuste"] == "Se compran 20 y no 50: el máximo para cada empresa es $ 203,00."
    assert comprar((20_300, 10_100))["cantidad_validada"] == 10
    r = comprar((200_000, 0))
    assert (r["validacion"], r["cantidad_validada"], r["calculos"]["ajuste"]) == ("APROBADA", 50, None)


def test_con_la_parte_completa_no_se_compra_mas():
    for tope in ((20_300, 20_200), (20_300, 90_000)):
        r = comprar(tope)
        assert r["validacion"] == "VETADA" and r["vetos"][0]["codigo"] == "TOPE_EMPRESA"


def test_una_accion_mas_cara_que_el_maximo_se_compra_de_a_una_y_una_sola_vez():
    r = comprar((20_000, 0), precio=30_000)
    assert (r["validacion"], r["cantidad_validada"]) == ("AJUSTADA", 1)
    assert comprar((20_000, 30_300), precio=30_000)["vetos"][0]["codigo"] == "TOPE_EMPRESA"
    assert comprar((20_000, 0), precio=30_000, saldo=25_000)["vetos"][0]["codigo"] == "SALDO_INSUFICIENTE"


def test_partes_iguales_entre_las_empresas_y_al_costo(ctx):  # noqa: F811
    with ctx.begin() as c:
        config = cfg(c)
        assert sim.tope_por_empresa(c, RUN, "AAA", config, 10) == (100_000, 0)
        assert sim.tope_por_empresa(c, RUN, "AAA", config, 8) == (125_000, 0)  # se archivaron dos
        sim.enviar(c, "acc1", RUN, orden(limite=990, qty=10), config)
        procesar(c, 3, config)
        lote = sim.cartera(c, RUN, "AAA", config, True)["lotes"][0]
        maximo, puesto = sim.tope_por_empresa(c, RUN, "AAA", config, 10)
        assert puesto == lote["costo"] and maximo == 100_000  # lo comprado sigue siendo parte de la cuenta
        assert sim.tope_por_empresa(c, RUN, "BBB", config, 10) == (100_000, 0)
        # una venta pendiente no libera lugar hasta que se ejecuta
        sim.enviar(c, "acc1", RUN, orden("VENTA", limite=5000, qty=10, i=3, lot_id=lote["id"]), config)
        assert sim.tope_por_empresa(c, RUN, "AAA", config, 10)[1] == puesto


def test_en_real_cuenta_lo_que_hay_en_iol(ctx):  # noqa: F811
    with ctx.begin() as c:
        config = sim.con_saldo_real(cfg(c), {"iol_cash": 400_000, "iol_costs": {"AAA": 90_000, "ZZZ": 10_000}})
        assert sim.tope_por_empresa(c, RUN, "AAA", config, 5) == (100_000, 90_000)
        assert sim.tope_por_empresa(c, RUN, "BBB", config, 5) == (100_000, 0)


def test_el_corte_reparte_entre_las_que_se_siguen_sin_contar_las_archivadas(ctx, monkeypatch):  # noqa: F811
    vistos = []

    def decidir(*_, intencion, cartera, instrumento, **__):
        vistos.append((instrumento["simbolo"], intencion, cartera["tope"]))
        return {"estado": "DECIDIDA", "accion": "ESPERAR"}
    monkeypatch.setattr(cycle, "autorizar", decidir)
    snap = scenario.snapshot("2026-12-18 12:30", scripted=False)
    snap["assets"][0]["archived"] = True
    with ctx.begin() as c:
        cycle.run_cut(c, "acc1", "2026-12-18 12:30", snap, strategies.load("murphy"), run_id=RUN)
        capital = sim.patrimonio(c, RUN, sim.con_saldo_real(cycle.settings.values(c, "acc1"), None))
    assert [v[2] for v in vistos] == [(capital // 4, 0)] * 4 and snap["assets"][0]["symbol"] not in {v[0] for v in vistos}
