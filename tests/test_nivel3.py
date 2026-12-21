"""Nivel 3: propuesta, controles de Python (ajuste y veto), estados y registro. Datos ficticios."""

import pytest
from test_nivel1 import CORTE, INSTRUMENTO, datos

from backend import central_log as log
from backend import store, strategies
from backend.nivel2.interprete import INTERPRETES
from backend.nivel3 import decisor
from backend.nivel3.proponente import PROPONENTES
from backend.store import accounts

CONFIG = {"nivel3.cantidad_maxima_compra": 1,
          "nivel3.comision_compra_pct": 0.5, "nivel3.comision_venta_pct": 0.5, "nivel3.horizonte_intradia": True}


def con_delta(valor=50):
    """Perfil con delta mínimo por unidad (I-034): hoy Murphy no lo declara."""
    e = strategies.load("murphy")
    e["configuracion"]["parametros"]["delta_minimo_neto_por_unidad"] = valor
    return e
CARTERA = {"saldo_disponible": 100_000, "lotes": []}


@pytest.fixture
def acc(db):
    store.initialize(db)
    with db.begin() as c:
        c.execute(accounts.insert().values(id="acc1", google_sub="acc1", email="a@example.test"))
    return "acc1"


def nivel2(monkeypatch, direccion="ALCISTA", objetivo=1000, salida=None):
    """objetivo: mínimo (COMPRA) o máximo (VENTA) defendible; salida: el mayor precio del recorrido posterior."""
    def interprete(entrada):
        return {"estado": "PARCIAL" if objetivo is None else "COMPLETO", "motivo": None, "intencion": entrada["intencion"],
                "horizonte": entrada["horizonte"], "escenarios": [{
                    "id": "principal", "principal": True, "direccion": direccion,
                    "recorrido_temporal": [{"hora": entrada["corte"], "precio": entrada["ultimo"]["precio"], "tipo": "CORTE"},
                                           {"hora": "2026-12-18T15:00:00-03:00", "precio": salida or objetivo, "tipo": "EXTREMO"}],
                    "objetivo_precio": objetivo, "momento_objetivo": None, "incertidumbre": "x",
                    "fundamentos": [], "invalidacion": [], "referencias_evidencia": []}]}
    monkeypatch.setitem(INTERPRETES, "prueba", (interprete, "t"))


def decidir(db, acc, intencion="COMPRA", config=None, cartera=None, d=None, proponente=None, estrategia=None):
    with db.begin() as c:
        return decisor.decidir(
            c, acc, intencion=intencion, instrumento=INSTRUMENTO, corte=CORTE,
            datos=d or datos([100 + i for i in range(60)], ultimo=1000), cartera=cartera or CARTERA,
            estrategia=estrategia or strategies.load("murphy"), config=config or CONFIG, day="2026-12-18", mode="simulacion",
            proponente=proponente)


def registro(db, acc, **filtros):
    with db.begin() as c:
        return log.query(c, acc, **filtros)


def test_compra_viable_se_aprueba_y_queda_registrada_con_su_proyeccion(db, acc, monkeypatch):
    nivel2(monkeypatch, objetivo=1000, salida=1100)  # el precio (1000) ya está en el mínimo previsto
    r = decidir(db, acc, estrategia=con_delta())
    assert r["estado"] == "DECIDIDA" and r["accion"] == "COMPRAR" and r["validacion"] == "APROBADA"
    assert r["cantidad_validada"] == 1 and r["calculos"]["neto_esperado"] == 100 - 5 - 6 and r["vetos"] == []
    (d,) = registro(db, acc, level="3", kind="DECISION")
    (n2,) = registro(db, acc, level="2", kind="RESULTADO")
    assert d["result"] == "DECIDIDA" and d["origin_id"] == n2["id"] and d["detail"]["propuesta_original"]["accion"] == "COMPRAR"
    assert d["detail"]["calculos"]["delta_minimo"] is None and d["strategy"] == "murphy"  # se exige al vender


def test_python_ajusta_el_exceso_de_cantidad_y_revalida(db, acc, monkeypatch):
    nivel2(monkeypatch)
    monkeypatch.setitem(PROPONENTES, "grande", (lambda e: {"evaluable": True, "accion": "COMPRAR", "modalidad": "INMEDIATA",
                                                          "precio": 1000, "cantidad": 10, "lote": None, "motivo": "x"}, "t"))
    r = decidir(db, acc, proponente="grande")
    assert r["validacion"] == "AJUSTADA" and r["cantidad_propuesta"] == 10 and r["cantidad_validada"] == 1
    assert r["accion"] == "COMPRAR"


def test_veto_por_delta_saldo_o_parametro_no_definido_deja_esperar_y_conserva_la_propuesta(db, acc, monkeypatch):
    nivel2(monkeypatch, objetivo=1000, salida=1010)
    r = decidir(db, acc, estrategia=con_delta())  # decisión 101: la ganancia no frena la compra
    assert r["accion"] == "COMPRAR" and r["validacion"] == "APROBADA"
    r = decidir(db, acc)
    assert r["accion"] == "COMPRAR" and r["validacion"] == "APROBADA"
    assert r["propuesta_original"]["accion"] == "COMPRAR" and r["estado"] == "DECIDIDA"
    nivel2(monkeypatch, objetivo=1000, salida=1100)
    r = decidir(db, acc, cartera={"saldo_disponible": 500, "lotes": []})
    assert r["vetos"][0]["codigo"] == "SALDO_INSUFICIENTE" and r["accion"] == "ESPERAR"
    r = decidir(db, acc, config={**CONFIG, "nivel3.comision_compra_pct": None})
    assert r["vetos"][0]["codigo"] == "PARAMETRO_NO_DEFINIDO" and "comision_compra_pct" in r["motivo"]
    assert "VETADA" in registro(db, acc, level="3", kind="DECISION")[-1]["detail"]["validacion"]
    assert registro(db, acc, level="3", kind="INCIDENCIA") == []  # un veto de negocio no es una incidencia técnica


def test_esperar_fundado_es_una_decision_distinta_de_no_evaluable(db, acc, monkeypatch):
    nivel2(monkeypatch, direccion="BAJISTA", objetivo=900)
    r = decidir(db, acc)
    assert (r["estado"], r["accion"], r["validacion"]) == ("DECIDIDA", "ESPERAR", "APROBADA")
    monkeypatch.undo()
    r = decidir(db, acc)  # el intérprete de prueba del nivel 2 no entrega objetivo
    assert (r["estado"], r["accion"]) == ("NO_EVALUABLE", None) and "objetivo" in r["motivo"]
    r = decidir(db, acc, d=datos([100] * 10, ultimo=1000))  # evidencia insuficiente en el nivel 1
    assert r["estado"] == "NO_EVALUABLE" and "nivel 2" in r["motivo"]


def test_venta_de_un_lote_con_delta_y_sin_delta(db, acc, monkeypatch):
    nivel2(monkeypatch, objetivo=1100)
    cartera = {"saldo_disponible": 0, "lotes": [{"id": "A", "cantidad": 1, "costo": 900}]}
    r = decidir(db, acc, intencion="VENTA", cartera=cartera, estrategia=con_delta())
    assert (r["accion"], r["validacion"], r["precio_limite"]) == ("VENDER", "APROBADA", 1100)
    assert r["calculos"]["neto_esperado"] == 1100 - 900 - 6
    cartera = {"saldo_disponible": 0, "lotes": [{"id": "A", "cantidad": 1, "costo": 1095}]}
    r = decidir(db, acc, intencion="VENTA", cartera=cartera, estrategia=con_delta())
    assert r["validacion"] == "VETADA" and r["vetos"][0]["codigo"] == "DELTA_INSUFICIENTE" and r["accion"] == "ESPERAR"
    r = decidir(db, acc, intencion="VENTA", cartera={**cartera, "lotes": [{"id": "A", "cantidad": 1, "costo": 1500}]})
    assert r["accion"] == "VENDER"  # Murphy puede vender en pérdida: el delta es solo de otro perfil (I-034)


def test_horizonte_deshabilitado_no_consulta_al_nivel_2(db, acc, monkeypatch):
    nivel2(monkeypatch)
    r = decidir(db, acc, config={**CONFIG, "nivel3.horizonte_intradia": False})
    assert r["estado"] == "NO_EVALUABLE" and r["vetos"][0]["codigo"] == "HORIZONTE_NO_HABILITADO"
    assert registro(db, acc, level="2") == []


def test_falla_del_nivel_2_o_del_proponente_interrumpe(db, acc, monkeypatch):
    monkeypatch.setitem(INTERPRETES, "prueba", (lambda e: (_ for _ in ()).throw(TimeoutError("x")), "t"))
    r = decidir(db, acc)
    assert r["estado"] == "INTERRUMPIDA" and r["incidencia_id"]
    nivel2(monkeypatch)
    monkeypatch.setitem(PROPONENTES, "roto", (lambda e: 1 / 0, "t"))
    r = decidir(db, acc, proponente="roto")
    assert r["estado"] == "INTERRUMPIDA"
    inc = registro(db, acc, level="3", kind="INCIDENCIA")
    assert inc[0]["code"] == "PROPONENTE_FALLO" and inc[0]["severity"] == "CRITICA"


def test_fuera_de_horario_y_orden_pendiente_vetan(db, acc, monkeypatch):
    nivel2(monkeypatch, objetivo=1000, salida=1100)
    r = decidir(db, acc, cartera={**CARTERA, "mercado_abierto": False})
    assert r["vetos"][0]["codigo"] == "FUERA_DE_HORARIO" and r["accion"] == "ESPERAR"
    pend = [{"id": 1, "lado": "COMPRA", "tipo": "PROGRAMADA", "cantidad": 1, "limite": 900}]
    r = decidir(db, acc, cartera={**CARTERA, "ordenes_pendientes": pend})
    assert r["vetos"][0]["codigo"] == "ORDEN_PENDIENTE"


def test_ganancia_minima_se_exige_al_vender_y_no_al_comprar(db, acc, monkeypatch):
    """Decisión 101 (titular: «se configura el valor mínimo de ganancia, no para la compra, para la venta»)."""
    nivel2(monkeypatch, objetivo=1000, salida=1010)  # sube 10, los costos son 11: igual compra en el mínimo
    r = decidir(db, acc, config={**CONFIG, "nivel3.ganancia_minima_operacion": 5000})
    assert r["accion"] == "COMPRAR" and r["vetos"] == []
    nivel2(monkeypatch, objetivo=1100)
    lote = {"saldo_disponible": 0, "lotes": [{"id": "A", "cantidad": 1, "costo": 900}]}  # neto 1100-900-6 = 194
    assert decidir(db, acc, intencion="VENTA", cartera=lote,
                   config={**CONFIG, "nivel3.ganancia_minima_operacion": 194})["accion"] == "VENDER"
    r = decidir(db, acc, intencion="VENTA", cartera=lote, config={**CONFIG, "nivel3.ganancia_minima_operacion": 195})
    assert (r["accion"], r["vetos"][0]["codigo"], r["calculos"]["delta_minimo"]) == ("ESPERAR", "DELTA_INSUFICIENTE", 195)
    # rige el mayor entre la preferencia y el delta de la estrategia
    r = decidir(db, acc, intencion="VENTA", cartera=lote, config={**CONFIG, "nivel3.ganancia_minima_operacion": 10},
                estrategia=con_delta(300))
    assert r["calculos"]["delta_minimo"] == 300 and r["accion"] == "ESPERAR"


def test_el_corte_muestra_la_propuesta_frenada_y_sus_numeros(db, acc, monkeypatch):
    """Decisión 92 (titular: «¿por qué no hizo compra programada? ¿dónde indica el motivo?»)."""
    from backend.panel_simulado import resumen_decisiones
    nivel2(monkeypatch, objetivo=1100)
    lote = {"saldo_disponible": 0, "lotes": [{"id": "A", "cantidad": 1, "costo": 1095}]}
    r = decidir(db, acc, intencion="VENTA", cartera=lote, config={**CONFIG, "nivel3.ganancia_minima_operacion": 50})
    (d,) = resumen_decisiones([r])
    assert d["veto"] == "DELTA_INSUFICIENTE" and d["propuesta"]["accion"] == "VENDER" and d["propuesta"]["precio"] == 1100
    assert d["calculos"]["neto_esperado"] == 1100 - 1095 - 6 and d["calculos"]["delta_minimo"] == 50


def test_venta_en_el_dia_usa_la_comision_intradiaria(db, acc, monkeypatch):
    """Decisión 102: lote abierto el mismo día del corte → costo de venta intradiaria."""
    nivel2(monkeypatch, objetivo=10000)
    config = {**CONFIG, "nivel3.comision_venta_intradia_pct": 0.1}
    hoy = {"saldo_disponible": 0, "lotes": [{"id": "A", "cantidad": 1, "costo": 9000, "abierto": CORTE[:10] + " 10:40"}]}
    assert decidir(db, acc, intencion="VENTA", cartera=hoy, config=config)["calculos"]["costo_venta"] == 10
    ayer = {"saldo_disponible": 0, "lotes": [{"id": "A", "cantidad": 1, "costo": 9000, "abierto": "2026-12-17 10:40"}]}
    assert decidir(db, acc, intencion="VENTA", cartera=ayer, config=config)["calculos"]["costo_venta"] == 50
