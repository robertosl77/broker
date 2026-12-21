"""Contrato intradiario de N2 a N3 (#76). Datos ficticios, sin IA externa."""
from copy import deepcopy

import pytest
import sqlalchemy as sa

from backend import central_log as log, cycle, gemini_cliente, ollama_cliente, settings, strategies
from backend.nivel2.contrato import validar_salida
from backend.store import sim_orders
from test_nivel2 import acc, corrida_con_lote, snapshot_con_tenencia  # noqa: F401


CORTE = "2026-12-18T11:20:00-03:00"
FUTURO = "2026-12-18T12:00:00-03:00"


@pytest.fixture
def contrato_compra():
    solicitud = {"intencion": "COMPRA", "horizonte": "INTRADIA", "corte": CORTE,
                 "datos": {"ultimo": {"precio": 1000}}}
    salida = {"estado": "COMPLETO", "intencion": "COMPRA", "horizonte": "INTRADIA",
              "escenarios": [{"id": "principal", "principal": True, "direccion": "ALCISTA",
                              "recorrido_temporal": [{"hora": CORTE, "precio": 1000, "tipo": "CORTE"},
                                                     {"hora": FUTURO, "precio": 950, "tipo": "EXTREMO"}],
                              "objetivo_precio": 950, "momento_objetivo": FUTURO,
                              "incertidumbre": "media", "fundamentos": [], "invalidacion": [],
                              "referencias_evidencia": []}]}
    return solicitud, salida


@pytest.mark.parametrize("valor", [-200, 0, True, 9.5, "950"])
def test_objetivo_invalido(contrato_compra, valor):
    sol, out = contrato_compra
    out["escenarios"][0]["objetivo_precio"] = valor
    assert "objetivo de precio" in validar_salida(out, sol)


@pytest.mark.parametrize("valor", [-1, 0, True, 9.5, "950", None])
def test_precio_de_punto_invalido(contrato_compra, valor):
    sol, out = contrato_compra
    out["escenarios"][0]["recorrido_temporal"][1]["precio"] = valor
    assert "precio entero positivo" in validar_salida(out, sol)


@pytest.mark.parametrize("hora", ["incorrecta", "12:00", "2026-12-18T12:00:00", "2026-12-18T12:00:00+00:00",
                                "2026-12-17T12:00:00-03:00", "2026-12-19T12:00:00-03:00",
                                "2026-12-18T11:19:59-03:00", "2026-12-18T16:30:01-03:00"])
def test_horas_invalidas_en_puntos_y_objetivo(contrato_compra, hora):
    sol, out = contrato_compra
    otro = deepcopy(out)
    out["escenarios"][0]["recorrido_temporal"][1]["hora"] = hora
    assert "hora de cada punto" in validar_salida(out, sol)
    otro["escenarios"][0]["momento_objetivo"] = hora
    assert "momento del objetivo" in validar_salida(otro, sol)


def test_orden_temporal_y_datos_del_corte(contrato_compra):
    sol, out = contrato_compra
    puntos = out["escenarios"][0]["recorrido_temporal"]
    puntos.append({"hora": "2026-12-18T11:50:00-03:00", "precio": 970, "tipo": "EXTREMO"})
    assert "orden cronológico" in validar_salida(out, sol)
    puntos.pop()
    puntos[0]["precio"] = 999
    assert "cotización conocida" in validar_salida(out, sol)
    puntos[0]["precio"] = 1000
    puntos[1]["hora"] = CORTE
    assert "Solo el primer punto" in validar_salida(out, sol)


def test_objetivos_coherentes_por_intencion_y_limite_del_cierre(contrato_compra):
    sol, out = contrato_compra
    e = out["escenarios"][0]
    assert validar_salida(out, sol) is None
    e["objetivo_precio"] = 1000  # la curva afirma que el precio baja hasta 950
    assert "mínimo" in validar_salida(out, sol)
    sol["intencion"] = out["intencion"] = "VENTA"
    e["objetivo_precio"] = 950
    assert "máximo" in validar_salida(out, sol)
    e["objetivo_precio"] = 1000
    e["momento_objetivo"] = "2026-12-18T16:30:00-03:00"
    assert validar_salida(out, sol) is None


def test_parcial_sin_objetivo_e_indeterminado_sin_escenarios(contrato_compra):
    sol, out = contrato_compra
    e = out["escenarios"][0]
    e.update(objetivo_precio=None, momento_objetivo=None)
    assert "PARCIAL" in validar_salida(out, sol)
    out["estado"] = "PARCIAL"
    assert validar_salida(out, sol) is None
    out["estado"] = "INDETERMINADO"
    assert validar_salida(out, sol) is not None
    out["escenarios"] = []
    assert validar_salida(out, sol) is None


@pytest.mark.parametrize("motor", ["ollama", "gemini"])
def test_salida_invalida_no_llega_a_emitir_orden_y_corta_el_barrido(db, acc, monkeypatch, motor):
    snap = snapshot_con_tenencia()
    run = corrida_con_lote(db, acc, "EDN")
    settings.save(db, acc, "nivel2.interprete", motor, lambda *_: True)
    proveedor = ollama_cliente if motor == "ollama" else gemini_cliente

    def chat(config, sistema, usuario, esquema):
        precio = usuario["ultimo"]["precio"]
        return {"estado": "COMPLETO", "motivo": None, "escenarios": [{
            "id": "principal", "principal": True, "direccion": "ALCISTA",
            "recorrido_temporal": [{"hora": usuario["corte"], "precio": precio, "tipo": "CORTE"},
                                   {"hora": "incorrecta", "precio": -1, "tipo": "EXTREMO"}],
            "objetivo_precio": precio, "momento_objetivo": None,
            "incertidumbre": "media", "fundamentos": [], "invalidacion": []}]}, {"modelo": "ficticio"}
    monkeypatch.setattr(proveedor, "chat", chat)
    with db.begin() as c:
        antes = c.scalar(sa.select(sa.func.count()).select_from(sim_orders))
        decisiones = cycle.run_cut(c, acc, "2026-12-18 11:20", snap, strategies.load("murphy"), run_id=run)
        despues = c.scalar(sa.select(sa.func.count()).select_from(sim_orders))
        incidencias = log.query(c, acc, level="2", kind="INCIDENCIA")
    assert len(decisiones) == 1 and decisiones[0]["estado"] == "INTERRUMPIDA"
    assert decisiones[0]["intencion"] == "VENTA" and not decisiones[0].get("orden_id")
    assert despues == antes
    assert incidencias[0]["code"] == "SALIDA_INVALIDA" and incidencias[0]["severity"] == "CRITICA"
