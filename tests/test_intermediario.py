"""Intermediario simulado: órdenes pendientes, parciales, coexistencia, reservas y vencimiento. Datos ficticios."""

import pytest

from backend import central_log as log
from backend import settings, store
from backend.intermediario import simulado as sim
from backend.store import accounts, sim_runs

RUN = "run1"
# barra 0 = 10:30; índice = (minutos - 630) // 5
PRECIOS = [1000, 1000, 990, 980, 1010, 1020, 1030]
VOLUMENES = [100, 100, 100, 100, 100, 100, 100]


@pytest.fixture
def ctx(db):
    store.initialize(db)
    with db.begin() as c:
        c.execute(accounts.insert().values(id="acc1", google_sub="acc1", email="a@example.test"))
        c.execute(sim_runs.insert().values(id=RUN, account_id="acc1", real_anchor=0, virtual_anchor=0))
    return db


def hora(i):
    m = 630 + 5 * i
    return f"2026-12-18 {m // 60:02d}:{m % 60:02d}"


def cfg(c, **extra):
    return {**settings.values(c), "nivel3.comision_compra_pct": 1.0, "nivel3.comision_venta_pct": 1.0,
            "nivel3.delta_perdida_diaria_empresa": None, "simulador.capital_inicial": 1_000_000, "simulador.participacion_volumen_pct": 50, **extra}


def orden(side="COMPRA", kind="PROGRAMADA", limite=990, qty=10, i=0, lot_id=None):
    return {"symbol": "AAA", "side": side, "kind": kind, "limit_price": limite, "qty": qty, "lot_id": lot_id,
            "decision_id": None, "stamp": hora(i), "precio_referencia": 1000}


def procesar(c, i, config):
    sim.procesar(c, "acc1", RUN, hora(i), {"AAA": {"prices": PRECIOS, "volume": VOLUMENES}}, config)


def test_compra_programada_que_nunca_llega_queda_pendiente_y_vence_al_cierre(ctx):
    with ctx.begin() as c:
        config = cfg(c)
        oid = sim.enviar(c, "acc1", RUN, orden(limite=500), config)
        _, reservado, disponible = sim.saldo(c, RUN, config)
        assert reservado == 500 * 10 + 50 and disponible == 1_000_000 - reservado  # reserva con comisión
        procesar(c, 6, config)
        assert [o["state"] for o in sim.pendientes(c, RUN)] == ["PENDIENTE"]
        sim.cerrar_rueda(c, "acc1", RUN, hora(78))
        assert sim.pendientes(c, RUN) == []
        assert sim.saldo(c, RUN, config)[1:] == (0, 1_000_000)  # reserva liberada, nada ejecutado
        ev = log.query(c, "acc1", kind="EJECUCION") + log.query(c, "acc1", kind="ORDEN")
        assert [(e["result"], e["origin_id"]) for e in ev] == [("VENCIDA", None)] and oid


def test_ejecucion_parcial_por_volumen_y_un_lote_por_orden(ctx):
    with ctx.begin() as c:
        config = cfg(c)  # 50 % de 100 = 50 unidades por barra
        sim.enviar(c, "acc1", RUN, orden(kind="INMEDIATA", limite=None, qty=120), config)
        procesar(c, 1, config)  # barra 1: 50
        o = sim.pendientes(c, RUN)[0]
        assert (o["state"], o["filled_qty"]) == ("PARCIAL", 50)
        procesar(c, 3, config)  # barras 2 y 3: 50 + 20
        assert sim.pendientes(c, RUN) == []
        r = sim.resumen(c, RUN, config)
        assert r["ordenes"][0]["state"] == "EJECUTADA" and r["ordenes"][0]["filled_qty"] == 120
        assert len(r["lotes"]) == 1 and r["lotes"][0]["qty"] == 120  # una orden de compra, un lote


def test_programada_no_ejecuta_a_precios_ya_vistos_y_es_idempotente(ctx):
    with ctx.begin() as c:
        config = cfg(c)
        sim.enviar(c, "acc1", RUN, orden(limite=990, qty=10, i=3), config)  # enviada en la barra 3 (precio 980)
        procesar(c, 3, config)
        assert sim.pendientes(c, RUN)[0]["filled_qty"] == 0  # la barra 3 ya se vio
        procesar(c, 4, config)  # 1010 > 990: no cumple
        assert sim.pendientes(c, RUN)[0]["filled_qty"] == 0
        sim.enviar(c, "acc1", RUN, orden(limite=1015, qty=10, i=3), config)
        procesar(c, 4, config)
        procesar(c, 4, config)  # repetir el mismo corte no duplica
        r = sim.resumen(c, RUN, config)
        assert [o["filled_qty"] for o in r["ordenes"]] == [0, 10] and len(r["lotes"]) == 1


def test_compra_y_venta_del_mismo_instrumento_coexisten_y_reservan_unidades(ctx):
    with ctx.begin() as c:
        config = cfg(c)
        sim.enviar(c, "acc1", RUN, orden(kind="INMEDIATA", limite=None, qty=10), config)
        procesar(c, 1, config)
        lote = sim.resumen(c, RUN, config)["lotes"][0]
        assert lote["qty_remaining"] == 10
        # venta programada de 4 por encima del mercado: queda pendiente y reserva unidades
        sim.enviar(c, "acc1", RUN, orden(side="VENTA", limite=2000, qty=4, i=1, lot_id=lote["id"]), config)
        # compra programada del mismo instrumento a la vez
        sim.enviar(c, "acc1", RUN, orden(limite=500, qty=1, i=1), config)
        cartera = sim.cartera(c, RUN, "AAA", config, True)
        assert cartera["lotes"][0]["cantidad"] == 6  # 10 - 4 reservadas por la venta pendiente
        assert {o["lado"] for o in cartera["ordenes_pendientes"]} == {"COMPRA", "VENTA"}


def test_venta_reduce_el_lote_y_lo_cierra(ctx):
    with ctx.begin() as c:
        config = cfg(c, **{"simulador.participacion_volumen_pct": 100})
        sim.enviar(c, "acc1", RUN, orden(kind="INMEDIATA", limite=None, qty=10), config)
        procesar(c, 1, config)
        lote = sim.resumen(c, RUN, config)["lotes"][0]
        sim.enviar(c, "acc1", RUN, orden(side="VENTA", kind="INMEDIATA", limite=None, qty=4, i=1, lot_id=lote["id"]), config)
        procesar(c, 2, config)
        l1 = sim.resumen(c, RUN, config)["lotes"][0]
        assert (l1["qty_remaining"], l1["state"]) == (6, "PARCIALMENTE_VENDIDO")
        sim.enviar(c, "acc1", RUN, orden(side="VENTA", kind="INMEDIATA", limite=None, qty=6, i=2, lot_id=lote["id"]), config)
        procesar(c, 3, config)
        l2 = sim.resumen(c, RUN, config)["lotes"][0]
        assert (l2["qty_remaining"], l2["cost_remaining"], l2["state"]) == (0, 0, "CERRADO")
        ev = log.query(c, "acc1", kind="EJECUCION")
        assert any("resultado_neto" in e["detail"] for e in ev)


def test_modo_del_log_distingue_simulacion(ctx):
    with ctx.begin() as c:
        config = cfg(c)
        sim.enviar(c, "acc1", RUN, orden(kind="INMEDIATA", limite=None, qty=1), config)
        procesar(c, 1, config)
        assert log.query(c, "acc1", kind="EJECUCION", mode="simulacion")
        assert log.query(c, "acc1", kind="EJECUCION", mode="real") == []


def test_ciclo_de_punta_a_punta_una_compra_por_corte_y_empresa(ctx, monkeypatch):
    from backend import cycle, scenario, strategies
    from backend.nivel2.interprete import INTERPRETES

    def interprete(entrada):
        return {"estado": "COMPLETO", "motivo": None, "intencion": entrada["intencion"], "horizonte": entrada["horizonte"],
                "escenarios": [{"id": "p", "principal": True, "direccion": "ALCISTA",
                                "recorrido_temporal": [{"hora": entrada["corte"], "precio": entrada["ultimo"]["precio"], "tipo": "CORTE"},
                                                       {"hora": "2026-12-18T16:00:00-03:00", "precio": entrada["ultimo"]["precio"] * 2, "tipo": "EXTREMO"}],
                                # COMPRA: el mínimo es el precio actual (compra inmediata); VENTA: el máximo, el doble
                                "objetivo_precio": entrada["ultimo"]["precio"] * (1 if entrada["intencion"] == "COMPRA" else 2), "momento_objetivo": None,
                                "incertidumbre": "x", "fundamentos": [], "invalidacion": [], "referencias_evidencia": []}]}

    monkeypatch.setitem(INTERPRETES, "prueba", (interprete, "t"))
    snap = scenario.snapshot("2026-12-18 12:30", scripted=False)
    with ctx.begin() as c:
        out = cycle.run_cut(c, "acc1", "2026-12-18 12:30", snap, strategies.load("murphy"), run_id=RUN)
        ordenes = sim.resumen(c, RUN, settings.values(c))["ordenes"]
        out2 = cycle.run_cut(c, "acc1", "2026-12-18 12:40", snap, strategies.load("murphy"), run_id=RUN)
        ordenes2 = sim.resumen(c, RUN, settings.values(c))["ordenes"]
    simbolos = [a["symbol"] for a in snap["assets"]]
    assert all(d["accion"] == "COMPRAR" for d in out) and len(out) == len(simbolos)
    assert sorted(o["symbol"] for o in ordenes) == sorted(simbolos) and all(o["qty"] == 1 for o in ordenes)  # una por empresa
    assert len(ordenes2) >= len(ordenes)
    # decisión 106: la compra pendiente se revisa (acá el nivel 2 prevé lo mismo: se mantiene) y no se emite otra
    pendientes = {o["symbol"] for o in ordenes2 if o["state"] in ("PENDIENTE", "PARCIAL")}
    for d in out2:
        if d["instrumento"] in pendientes and d["intencion"] == "COMPRA":
            assert d["accion"] == "MANTENER" and d["revision"]["id"] and not d.get("orden_id")


def costos_venta(c):
    import sqlalchemy as sa

    from backend.store import sim_fills
    return list(c.execute(sa.select(sim_fills.c.fee).where(sim_fills.c.side == "VENTA").order_by(sim_fills.c.id)).scalars())


def test_venta_en_el_dia_usa_el_costo_intradiario_y_en_otra_rueda_el_comun(ctx):
    """Decisión 102: IOL bonifica la venta en el día de lo comprado ese día; solo quedan los derechos estimados."""
    with ctx.begin() as c:
        config = cfg(c, **{"nivel3.comision_venta_intradia_pct": 0.1})
        sim.enviar(c, "acc1", RUN, orden(kind="INMEDIATA", limite=None, qty=20), config)
        procesar(c, 1, config)  # compra 20 a 1000, mismo día
        lote = sim.resumen(c, RUN, config)["lotes"][0]
        sim.enviar(c, "acc1", RUN, orden(side="VENTA", kind="INMEDIATA", limite=None, qty=10, i=1, lot_id=lote["id"]), config)
        procesar(c, 2, config)  # venta 10 a 990 en el día: 0,1 % = 10 (no 99)
        assert costos_venta(c) == [10]
        siguiente = "2026-12-19 10:30"
        sim.enviar(c, "acc1", RUN, {**orden(side="VENTA", kind="INMEDIATA", limite=None, qty=10, lot_id=lote["id"]),
                                    "stamp": siguiente}, config)
        sim.procesar(c, "acc1", RUN, "2026-12-19 10:35", {"AAA": {"prices": PRECIOS, "volume": VOLUMENES}}, config)
        assert costos_venta(c) == [10, 100]  # otra rueda: 1 % común sobre 10 × 1000


def test_programada_se_ejecuta_a_su_precio_limite_aunque_la_barra_baje_mas(ctx):
    """Decisión 105: la orden esperaba en la punta; si el precio la atraviesa, se ejecuta a su límite."""
    with ctx.begin() as c:
        config = cfg(c)
        sim.enviar(c, "acc1", RUN, orden(limite=995, qty=10, i=0), config)
        procesar(c, 3, config)  # barras 2 (990) y 3 (980) cumplen
        precios = [r.price for r in c.execute(sim.sim_fills.select())]
        assert precios and set(precios) == {995}


def test_delta_neto_empresa_revalida_ordenes_multiples_y_conserva_costos(ctx):
    """Con un margen de 10, una ganancia de 79 permite dos pérdidas de 30, no tres, incluso si estaban pendientes."""
    with ctx.begin() as c:
        config = cfg(c, **{"nivel3.delta_perdida_diaria_empresa": 10, "nivel3.comision_venta_intradia_pct": 1})
        activos = {"AAA": {"prices": [1000, 1000, 1100, 990, 990, 1020], "volume": [100] * 6}}
        sim.enviar(c, "acc1", RUN, orden(kind="INMEDIATA", limite=None, qty=4), config)
        sim.procesar(c, "acc1", RUN, hora(1), activos, config)
        lote = sim.resumen(c, RUN, config)["lotes"][0]
        sim.enviar(c, "acc1", RUN, orden(side="VENTA", kind="INMEDIATA", limite=None, qty=1, i=1, lot_id=lote["id"]), config)
        sim.procesar(c, "acc1", RUN, hora(2), activos, config)
        assert sim.resultado_del_dia_empresa(c, RUN, "AAA", "2026-12-18") == 79
        for _ in range(3):
            sim.enviar(c, "acc1", RUN, orden(side="VENTA", kind="INMEDIATA", limite=None, qty=1, i=2, lot_id=lote["id"]), config)
        sim.procesar(c, "acc1", RUN, hora(3), activos, config)
        assert sim.resultado_del_dia_empresa(c, RUN, "AAA", "2026-12-18") == 19
        assert sim.resultado_del_dia_empresa(c, RUN, "BBB", "2026-12-18") == 0
        assert len(sim.pendientes(c, RUN)) == 1
        assert sim.resumen(c, RUN, config)["lotes"][0]["qty_remaining"] == 1
        sim.procesar(c, "acc1", RUN, hora(3), activos, config)
        assert sim.resultado_del_dia_empresa(c, RUN, "AAA", "2026-12-18") == 19
        sim.procesar(c, "acc1", RUN, hora(5), activos, config)
        assert not sim.pendientes(c, RUN)
        assert sim.resultado_del_dia_empresa(c, RUN, "AAA", "2026-12-19") == 0
        assert sim.resumen(c, RUN, config)["lotes"][0]["qty_remaining"] == 0


def test_con_limite_cero_no_se_ejecuta_perdiendo_si_el_precio_baja_antes(ctx):
    """Decisión 229: aunque la orden ya esté enviada y lo ganado hoy cubra la pérdida, espera a un precio que no pierda."""
    with ctx.begin() as c:
        config = cfg(c, **{"nivel3.delta_perdida_diaria_empresa": 0, "nivel3.comision_venta_intradia_pct": 1})
        activos = {"AAA": {"prices": [1000, 1000, 1100, 990, 990, 1100], "volume": [100] * 6}}
        sim.enviar(c, "acc1", RUN, orden(kind="INMEDIATA", limite=None, qty=2), config)
        sim.procesar(c, "acc1", RUN, hora(1), activos, config)
        lote = sim.resumen(c, RUN, config)["lotes"][0]
        for i in (1, 2):
            sim.enviar(c, "acc1", RUN, orden(side="VENTA", kind="INMEDIATA", limite=None, qty=1, i=i, lot_id=lote["id"]), config)
            sim.procesar(c, "acc1", RUN, hora(i + 1), activos, config)
        sim.procesar(c, "acc1", RUN, hora(4), activos, config)
        assert sim.resultado_del_dia_empresa(c, RUN, "AAA", "2026-12-18") == 79 and len(sim.pendientes(c, RUN)) == 1
        sim.procesar(c, "acc1", RUN, hora(5), activos, config)
        assert sim.resultado_del_dia_empresa(c, RUN, "AAA", "2026-12-18") == 158 and not sim.pendientes(c, RUN)


def test_delta_perdida_aplica_cada_parcial_y_rechaza_exceso(ctx):
    with ctx.begin() as c:
        config = cfg(c, **{"nivel3.delta_perdida_diaria_empresa": 30, "nivel3.comision_venta_intradia_pct": 1,
                            "simulador.participacion_volumen_pct": 100})
        activos = {"AAA": {"prices": [1000, 1000, 990, 990], "volume": [100, 100, 1, 1]}}
        sim.enviar(c, "acc1", RUN, orden(kind="INMEDIATA", limite=None, qty=2), config)
        sim.procesar(c, "acc1", RUN, hora(1), activos, config)
        lote = sim.resumen(c, RUN, config)["lotes"][0]
        sim.enviar(c, "acc1", RUN, orden(side="VENTA", kind="INMEDIATA", limite=None, qty=2, i=1, lot_id=lote["id"]), config)
        sim.procesar(c, "acc1", RUN, hora(3), activos, config)
        assert sim.resultado_del_dia_empresa(c, RUN, "AAA", "2026-12-18") == -30
        assert sim.pendientes(c, RUN)[0]["filled_qty"] == 1
        assert sim.resumen(c, RUN, config)["lotes"][0]["cost_remaining"] == 1010
