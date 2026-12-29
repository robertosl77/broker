"""Nivel 4: consolidación del corte, cortes omitidos y panel alimentado por el simulador (decisión 73)."""

from datetime import date, datetime, time, timedelta

import pytest
import sqlalchemy as sa

from backend import central_log as log
from backend import panel_simulado, settings, simulation, store
from backend.intermediario import simulado as sim
from backend.nivel2.interprete import INTERPRETES
from backend.store import accounts, sim_cuts
from backend.worker import ZONE

DIA = date(2026, 12, 18)


@pytest.fixture
def acc(db):
    store.initialize(db)
    with db.begin() as c:
        c.execute(accounts.insert().values(id="acc1", google_sub="acc1", email="a@example.test"))
    # estos casos revisan el corte de las 10:30; la espera tras la apertura tiene su propio caso (decisión 79)
    settings.save(db, "acc1", "nivel4.espera_apertura_min", 0, lambda *_: True)
    return "acc1"


@pytest.fixture
def alcista(monkeypatch):
    """Nivel 2 falso con objetivo, para que haya compras (el intérprete de prueba no estima objetivos)."""
    def interprete(entrada):
        return {"estado": "COMPLETO", "motivo": None, "intencion": entrada["intencion"], "horizonte": entrada["horizonte"],
                "escenarios": [{"id": "p", "principal": True, "direccion": "ALCISTA",
                                "recorrido_temporal": [{"hora": entrada["corte"], "precio": entrada["ultimo"]["precio"], "tipo": "CORTE"},
                                                       {"hora": "2026-12-18T16:00:00-03:00", "precio": entrada["ultimo"]["precio"] * 2, "tipo": "EXTREMO"}],
                                # COMPRA: el mínimo es el precio actual (compra inmediata); VENTA: el máximo, el doble
                                "objetivo_precio": entrada["ultimo"]["precio"] * (1 if entrada["intencion"] == "COMPRA" else 2), "momento_objetivo": None,
                                "incertidumbre": "x", "fundamentos": [], "invalidacion": [], "referencias_evidencia": []}]}
    monkeypatch.setitem(INTERPRETES, "prueba", (interprete, "t"))


def datos(c, run, stamp):
    return c.scalar(sa.select(sim_cuts.c.data).where(sim_cuts.c.run_id == run["id"], sim_cuts.c.stamp == stamp))


def test_cada_corte_deja_su_resumen_en_el_log_y_en_el_panel(db, acc):
    with db.begin() as c:
        run = simulation.start(c, acc, time(10, 30), datetime(2026, 12, 18, 13, 0, tzinfo=ZONE), day=DIA)
        resumenes = log.query(c, acc, level="5", kind="RESULTADO")
        data = datos(c, run, "2026-12-18 10:30")
    assert len(resumenes) == 1 and resumenes[0]["result"] == "COMPLETO"
    # con el intérprete de prueba no hay objetivo: las compras quedan «no evaluables», sin órdenes
    assert resumenes[0]["detail"]["por_tipo"] == {"NO_EVALUABLE": 5}
    assert data["source"] == "simulador" and data["orders"] == [] and len(data["decisions"]) == 5
    assert data["cutSummary"]["resultado"] == "COMPLETO" and data["available"] == data["cash"]


def test_cortes_atrasados_se_omiten_sin_reproducirlos(db, acc):
    real = datetime(2026, 12, 18, 13, 0, tzinfo=ZONE)
    with db.begin() as c:
        run = simulation.start(c, acc, time(10, 30), real, day=DIA)
        # el motor estuvo detenido 45 minutos virtuales: al volver solo corre el corte vigente (11:10)
        simulation.advance(c, run, real + timedelta(minutes=45))
        stamps = [r for (r,) in c.execute(sa.select(sim_cuts.c.stamp).where(sim_cuts.c.run_id == run["id"]).order_by(sim_cuts.c.stamp))]
        incid = log.query(c, acc, code="CORTES_OMITIDOS")
    assert stamps == ["2026-12-18 10:30", "2026-12-18 11:10"]
    assert incid[0]["detail"]["omitidos"] == ["2026-12-18 10:40", "2026-12-18 10:50", "2026-12-18 11:00"]
    assert simulation.cortes_omitidos("2026-12-18 10:30", "2026-12-18 10:40") == []
    assert simulation.cortes_omitidos("2026-12-17 16:30", "2026-12-18 10:40") == []


def test_el_panel_muestra_ordenes_lotes_y_saldo_del_simulador(db, acc, alcista):
    real = datetime(2026, 12, 18, 13, 0, tzinfo=ZONE)
    with db.begin() as c:
        run = simulation.start(c, acc, time(10, 30), real, day=DIA)
        primero = datos(c, run, "2026-12-18 10:30")
        for m in range(10, 60, 10):
            simulation.advance(c, run, real + timedelta(minutes=m))
        ultimo = datos(c, run, "2026-12-18 11:20")
        config = settings.values(c)
        efectivo, reservado, disponible = sim.saldo(c, run["id"], config)
        ordenes = sim.resumen(c, run["id"], config)["ordenes"]
    # una compra por empresa en el primer corte, con el motivo del nivel 3
    assert sorted(o["symbol"] for o in primero["orders"]) == ["AAPL", "EDN", "GGAL", "PAMP", "YPFD"]
    assert all(o["side"] == "Compra" and o["qty"] == 1 and o["reason"] for o in primero["orders"])
    assert all(d["accion"] == "COMPRAR" and d["orden"] for d in primero["decisions"])
    assert (ultimo["cash"], ultimo["reserved"], ultimo["available"]) == (efectivo, reservado, disponible)
    assert len(ultimo["orders"]) == len(ordenes)
    ejecutadas = [o for o in ultimo["orders"] if o["state"] == "EJECUTADA"]
    lotes = [x for a in ultimo["assets"] for x in a["lots"]]
    assert ejecutadas and len(lotes) == len({o["lot"] for o in ejecutadas})  # cada compra ejecutada, un lote
    assert all(o["fill"] and o["lot"].startswith("L") for o in ejecutadas)
    assert ultimo["fees"] > 0 and ultimo["realized"] == 0  # todavía no hubo ventas ejecutadas


def test_resultado_neto_de_una_venta(db, acc):
    from backend.store import sim_runs
    with db.begin() as c:
        c.execute(sim_runs.insert().values(id="r", account_id=acc, real_anchor=0, virtual_anchor=0))
        config = {**settings.values(c), "nivel3.comision_compra_pct": 1.0, "nivel3.comision_venta_pct": 1.0,
                  "nivel3.comision_venta_intradia_pct": 1.0, "simulador.participacion_volumen_pct": 100}
        precios, vol = [1000, 1000, 1200], [10, 10, 10]
        base = {"symbol": "AAA", "kind": "INMEDIATA", "limit_price": None, "qty": 2, "decision_id": None, "precio_referencia": 1000}
        sim.enviar(c, acc, "r", {**base, "side": "COMPRA", "lot_id": None, "stamp": "2026-12-18 10:30"}, config)
        sim.procesar(c, acc, "r", "2026-12-18 10:35", {"AAA": {"prices": precios, "volume": vol}}, config)
        lote = sim.resumen(c, "r", config)["lotes"][0]["id"]
        sim.enviar(c, acc, "r", {**base, "side": "VENTA", "lot_id": lote, "stamp": "2026-12-18 10:35"}, config)
        sim.procesar(c, acc, "r", "2026-12-18 10:40", {"AAA": {"prices": precios, "volume": vol}}, config)
        snap = {"assets": [{"symbol": "AAA", "prices": precios, "lots": []}]}
        v = panel_simulado.vista(c, "r", config, snap, [])
        # decisión 104: un corte guardado sin ejecuciones las recupera, solo hasta ese corte
        viejo = {"orders": [{k: x for k, x in o.items() if k != "fills"} for o in v["orders"]]}
        antes = panel_simulado.completar_ejecuciones(c, "r", "2026-12-18 10:35", viejo)
        assert [len(o["fills"]) for o in antes["orders"]] == [0, 1] or [len(o["fills"]) for o in antes["orders"]] == [1, 0]
        viejo = {"orders": [{k: x for k, x in o.items() if k != "fills"} for o in v["orders"]]}
        despues = panel_simulado.completar_ejecuciones(c, "r", "2026-12-18 10:40", viejo)
        assert all(len(o["fills"]) == 1 for o in despues["orders"])
    venta = next(o for o in v["orders"] if o["side"] == "Venta")
    # compra 2 × 1000 + 20 de comisión; venta 2 × 1200 − 24 de comisión → neto 356
    assert venta["net"] == 356 and v["realized"] == 356 and v["fees"] == 44
    compra = next(o for o in v["orders"] if o["side"] == "Compra")
    assert compra["pair"] == venta["pair"] == 1  # C1 y V1: la venta es del lote de esa compra
    assert v["assets"][0]["lots"] == [] and venta["fill"] == "10:40"
    assert venta["fills"] and venta["fills"][-1]["at"] == "10:40" and venta["fills"][-1]["qty"] >= 1  # decisión 104
    assert v["assets"][0]["realized"] == 356 and v["assets"][0]["openResult"] == 0  # resultado de la empresa


def test_ganancia_prevista_de_una_venta_que_espera(db, acc):
    """Decisión 245: lo que dejaría la venta, con las comisiones; si vendió una parte, las dos partes juntas."""
    from backend.store import sim_runs
    with db.begin() as c:
        c.execute(sim_runs.insert().values(id="r", account_id=acc, real_anchor=0, virtual_anchor=0))
        config = {**settings.values(c), "nivel3.comision_compra_pct": 1.0, "nivel3.comision_venta_pct": 2.0,
                  "nivel3.comision_venta_intradia_pct": 1.0, "simulador.participacion_volumen_pct": 100}
        precios, base = [1000, 1000, 1000, 1200, 1200], {"symbol": "AAA", "qty": 4, "decision_id": None, "precio_referencia": 1000}
        aaa = {"prices": precios, "volume": [10, 10, 10, 1, 10]}

        gana = []

        def venta(hora):
            sim.procesar(c, acc, "r", "2026-12-18 " + hora, {"AAA": aaa}, config)
            v = panel_simulado.vista(c, "r", config, {"assets": [{"symbol": "AAA", "prices": precios[:3], "lots": []}]}, [], "2026-12-18")
            gana.append(v["assets"][0]["gainFrom"])
            assert all(o["expectedNet"] is None for o in v["orders"] if o["side"] == "Compra")
            return next((o for o in v["orders"] if o["side"] == "Venta"), None)
        sim.enviar(c, acc, "r", {**base, "side": "COMPRA", "kind": "INMEDIATA", "limit_price": None, "lot_id": None, "stamp": "2026-12-18 10:30"}, config)
        venta("10:35")
        lote = sim.resumen(c, "r", config)["lotes"][0]["id"]
        sim.enviar(c, acc, "r", {**base, "side": "VENTA", "kind": "PROGRAMADA", "limit_price": 1200, "lot_id": lote, "stamp": "2026-12-18 10:35"}, config)
        # compra 4 × 1000 + 40; venta en el día 4 × 1200 − 48 → 712
        espera = venta("10:40")
        assert (espera["state"], espera["net"], espera["expectedNet"]) == ("PENDIENTE", None, 712)
        parcial = venta("10:45")
        assert (parcial["state"], parcial["net"], parcial["expectedNet"]) == ("PARCIAL", 178, 712)
        hecha = venta("10:50")
        assert (hecha["state"], hecha["net"], hecha["expectedNet"]) == ("EJECUTADA", 712, None)
        assert gana == [1021, 1021, 1021, None]  # decisión 248: 1010 / 0,99; vendido todo, no hay desde dónde ganar


def test_el_historial_de_decisiones_se_acumula_por_corte(db, acc):
    real = datetime(2026, 12, 18, 13, 0, tzinfo=ZONE)
    with db.begin() as c:
        run = simulation.start(c, acc, time(10, 30), real, day=DIA)
        simulation.advance(c, run, real + timedelta(minutes=10))
        data = datos(c, run, "2026-12-18 10:40")
    assert [d["stamp"] for d in data["dayDecisions"]] == ["10:30"] * 5 + ["10:40"] * 5
    assert len(data["decisions"]) == 5


def test_tras_la_apertura_se_espera_historia_antes_de_decidir(db, acc):
    """Decisión 79: el corte de las 10:30 solo observa; con 10 minutos de espera el primero que decide es 10:40."""
    settings.save(db, acc, "nivel4.espera_apertura_min", 10, lambda *_: True)
    from backend.nivel4.horario import se_puede_operar
    with db.connect() as c:
        config = settings.values(c, acc)
    assert not se_puede_operar("2026-12-18 10:30", config)
    assert se_puede_operar("2026-12-18 10:40", config)
    assert not se_puede_operar("2026-12-18 18:00", config)


def test_la_decision_del_corte_lleva_el_valor_estimado_del_nivel_2():
    """Decisión 83: el recuadro del corte muestra el valor estimado de la acción para cada intención."""
    d = {"instrumento": "EDN", "intencion": "COMPRA", "estado": "APROBADA", "accion": "COMPRAR", "motivo": "m",
         "vetos": [], "proyeccion": {"objetivo": 122650, "direccion": "ALCISTA"}}
    fila = panel_simulado.resumen_decisiones([d])[0]
    assert fila["estimado"] == 122650 and fila["direccion"] == "ALCISTA"
    assert panel_simulado.resumen_decisiones([{**d, "proyeccion": None}])[0]["estimado"] is None


def test_los_cortes_viejos_toman_el_valor_estimado_del_log(db, acc):
    """Un corte guardado antes de la decisión 83 completa el valor estimado con el registro del nivel 2."""
    with db.begin() as c:
        log.record(c, acc, day="2026-12-18", mode="simulacion", level="2", component="nivel2", kind=log.RESULTADO,
                   cut="2026-12-18T11:10:00-03:00", symbol="EDN", result="COMPLETO",
                   detail={"intencion": "COMPRA", "escenarios": [
                       {"principal": True, "objetivo_precio": 122580, "direccion": "ALCISTA",
                        "momento_objetivo": "2026-12-18T11:50:00-03:00", "incertidumbre": "MEDIA", "fundamentos": ["a"]}]})
        data = {"decisions": [{"symbol": "EDN", "intencion": "COMPRA"}, {"symbol": "GGAL", "intencion": "COMPRA"}]}
        panel_simulado.completar_estimados(c, acc, "2026-12-18 11:10", data)
    assert data["decisions"][0]["estimado"] == 122580 and data["decisions"][0]["momento"].startswith("2026-12-18T11:50")
    assert "estimado" not in data["decisions"][1]
