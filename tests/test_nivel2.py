"""Nivel 2: contrato, intérprete de prueba, errores críticos y ciclo del corte. Datos ficticios."""

import pytest
from test_nivel1 import CORTE, INSTRUMENTO, datos

from backend import central_log as log
from backend import cycle, store, strategies
from backend.nivel2 import contrato
from backend.nivel2.interprete import INTERPRETES
from backend.nivel2.proyector import proyectar
from backend.store import accounts


@pytest.fixture
def acc(db):
    store.initialize(db)
    with db.begin() as c:
        c.execute(accounts.insert().values(id="acc1", google_sub="acc1", email="a@example.test"))
    return "acc1"


def solicitud(d, intencion="COMPRA"):
    return {"intencion": intencion, "horizonte": "INTRADIA", "corte": CORTE, "instrumento": INSTRUMENTO,
            "datos": d, "estrategia": strategies.load("murphy")}


def cierres(n=60, paso=1):
    return [100 + paso * i for i in range(n)]


def test_proyeccion_parcial_sin_inventar_objetivo_ni_horario(db, acc):
    with db.begin() as c:
        r = proyectar(c, acc, solicitud(datos(cierres(), ultimo=1000)), day="2026-12-18", mode="simulacion")
        todo = log.query(c, acc, level="2")
    assert r["estado"] == "PARCIAL" and r["intencion"] == "COMPRA" and r["interprete"]["nombre"] == "prueba"
    e = r["escenarios"][0]
    assert e["principal"] and e["direccion"] == "ALCISTA" and len(r["escenarios"]) == 1
    assert e["objetivo_precio"] is None and e["momento_objetivo"] is None
    assert e["recorrido_temporal"] == [{"hora": CORTE, "precio": 1000, "tipo": "CORTE"}]
    usados = {(u["tecnica"], u["marco"]) for u in r["insumos"]["usados"]}
    assert {("medias_moviles", "1D"), ("rsi", "1D"), ("macd", "1D"), ("soporte_resistencia", "1D")} <= usados
    assert {a["tecnica"] for a in r["insumos"]["ausentes"]} >= {"rsi", "patrones_precio"}
    assert len(todo) == 1 and todo[0]["result"] == "PARCIAL" and todo[0]["detail"]["escenarios"] == r["escenarios"]
    assert todo[0]["strategy"] == "murphy"


def test_direccion_bajista_y_neutra(db, acc):
    with db.begin() as c:
        bajista = proyectar(c, acc, solicitud(datos(cierres(), ultimo=1)), day="d", mode="simulacion")
        neutra = proyectar(c, acc, solicitud(datos([100] * 30 + [1000] * 10 + [100] * 20, ultimo=200)), day="d", mode="simulacion")
    assert bajista["escenarios"][0]["direccion"] == "BAJISTA"
    assert neutra["escenarios"][0]["direccion"] == "NEUTRA"


def test_sin_resultados_validos_es_indeterminado_y_no_es_incidencia(db, acc):
    with db.begin() as c:
        r = proyectar(c, acc, solicitud(datos(cierres(10), ultimo=1000)), day="d", mode="simulacion")
        n2 = log.query(c, acc, level="2")
        n1 = log.query(c, acc, level="1", code="COBERTURA_INSUFICIENTE", kind="INCIDENCIA")
    assert r["estado"] == "INDETERMINADO" and r["escenarios"] == []
    assert [x["kind"] for x in n2] == ["RESULTADO"]  # una evidencia insuficiente no es un error del modelo
    assert n1  # la causa sí queda como incidencia del nivel 1


def test_salida_invalida_es_error_critico_con_incidencia(db, acc, monkeypatch):
    mala = lambda entrada: {"estado": "COMPLETO", "intencion": "VENTA", "horizonte": "INTRADIA", "escenarios": []}  # noqa: E731
    monkeypatch.setitem(INTERPRETES, "prueba", (mala, "x"))
    with db.begin() as c:
        r = proyectar(c, acc, solicitud(datos(cierres())), day="d", mode="simulacion")
        inc = log.query(c, acc, level="2", kind="INCIDENCIA")
    assert r["estado"] == "ERROR" and "coinciden" in r["motivo"]
    assert inc[0]["code"] == "SALIDA_INVALIDA" and inc[0]["severity"] == "CRITICA" and inc[0]["followup"] == "ABIERTA"


def test_fallo_del_interprete_es_error_critico(db, acc, monkeypatch):
    def roto(entrada):
        raise TimeoutError("sin respuesta")

    monkeypatch.setitem(INTERPRETES, "prueba", (roto, "x"))
    with db.begin() as c:
        r = proyectar(c, acc, solicitud(datos(cierres())), day="d", mode="simulacion")
        inc = log.query(c, acc, level="2", kind="INCIDENCIA")
    assert r["estado"] == "ERROR" and inc[0]["code"] == "INTERPRETE_FALLO" and "TimeoutError" in inc[0]["reason"]


def test_validador_del_contrato():
    sol = {"intencion": "COMPRA", "horizonte": "INTRADIA"}
    punto = {"hora": CORTE, "precio": 1000, "tipo": "CORTE"}
    esc = {"id": "a", "principal": True, "direccion": "ALCISTA", "recorrido_temporal": [punto], "objetivo_precio": 1200,
           "momento_objetivo": None, "incertidumbre": "x", "fundamentos": [], "invalidacion": [], "referencias_evidencia": []}
    ok = {"estado": "COMPLETO", "intencion": "COMPRA", "horizonte": "INTRADIA", "escenarios": [esc]}
    assert contrato.validar_salida(ok, sol) is None
    assert contrato.validar_salida({**ok, "escenarios": [{**esc, "probabilidad": 0.7}]}, sol)
    assert contrato.validar_salida({**ok, "escenarios": [esc, {**esc, "id": "b"}]}, sol)  # dos principales
    assert contrato.validar_salida({**ok, "escenarios": [{**esc, "recorrido_temporal": [{"hora": CORTE}]}]}, sol)
    assert contrato.validar_salida({**ok, "escenarios": [{**esc, "objetivo_precio": 12.5}]}, sol)
    assert contrato.validar_salida({**ok, "estado": "COMPLETO", "escenarios": []}, sol)
    assert contrato.validar_salida({**ok, "estado": "INDETERMINADO", "escenarios": []}, sol) is None


def snapshot_con_tenencia():
    from backend import scenario
    return scenario.snapshot("2026-12-18 11:20", scripted=False)


def corrida_con_lote(db, acc, symbol):
    """Corrida simulada con un lote abierto del instrumento (las ventas salen del intermediario)."""
    from backend.store import sim_lots, sim_orders, sim_runs
    with db.begin() as c:
        c.execute(sim_runs.insert().values(id="run1", account_id=acc, real_anchor=0, virtual_anchor=0))
        oid = c.execute(sim_orders.insert().values(
            run_id="run1", account_id=acc, symbol=symbol, side="COMPRA", kind="INMEDIATA", qty=1, filled_qty=1,
            reserved=0, state="EJECUTADA", created_stamp="2026-12-18 10:30", created_index=0,
            processed_index=0)).inserted_primary_key[0]
        c.execute(sim_lots.insert().values(run_id="run1", symbol=symbol, qty=1, qty_remaining=1, cost_remaining=100,
                                           state="ABIERTO", order_id=oid, opened_stamp="2026-12-18 10:30"))
    return "run1"


def test_ciclo_pide_ventas_antes_que_compras_y_se_interrumpe_ante_un_error_critico(db, acc, monkeypatch):
    snap = snapshot_con_tenencia()
    run = corrida_con_lote(db, acc, "EDN")
    with db.begin() as c:
        out = cycle.run_cut(c, acc, "2026-12-18 11:20", snap, strategies.load("murphy"), run_id=run)
    assert [(p["intencion"], p["instrumento"]) for p in out] == [("VENTA", "EDN")] + [("COMPRA", a["symbol"]) for a in snap["assets"]]

    def roto(entrada):
        raise TimeoutError("sin respuesta")

    monkeypatch.setitem(INTERPRETES, "prueba", (roto, "x"))
    with db.begin() as c:
        out = cycle.run_cut(c, acc, "2026-12-18 11:30", snap, strategies.load("murphy"), run_id=run)
        n4 = log.query(c, acc, level="4", kind="INCIDENCIA")
    assert len(out) == 1 and out[0]["estado"] == "INTERRUMPIDA"  # no se evaluó ninguna compra
    assert n4[0]["code"] == "CICLO_INTERRUMPIDO" and n4[0]["severity"] == "CRITICA"
    assert n4[0]["origin_id"] == out[0]["incidencia_id"] and len(n4[0]["detail"]["pendientes"]) == 5
