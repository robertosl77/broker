"""Nivel 3 con Ollama (decisión 85): propuesta del modelo, validación de Python, precálculo y semántica del
objetivo de COMPRA (mínimo defendible). Sin un Ollama real. Datos ficticios."""

from datetime import datetime, time

import pytest
import sqlalchemy as sa
from test_nivel1 import CORTE, INSTRUMENTO, datos
from test_nivel3 import CARTERA, CONFIG, nivel2

from backend import central_log as log
from backend import ollama_cliente, settings, store, strategies
from backend.nivel2.proyector import PRECALCULADAS
from backend.nivel3 import decisor
from backend.nivel3 import proponente as prop
from backend.store import accounts

CONFIG_OLLAMA = {**CONFIG, "nivel3.proponente": "ollama", "ollama.modelo": "modelo-prueba"}
LOTES = {"saldo_disponible": 0, "lotes": [{"id": 7, "cantidad": 2, "costo": 1800}]}


@pytest.fixture
def acc(db):
    store.initialize(db)
    with db.begin() as c:
        c.execute(accounts.insert().values(id="acc1", google_sub="acc1", email="a@example.test"))
    return "acc1"


def modelo(monkeypatch, respuesta):
    llamadas = []

    def chat(config, sistema, usuario, esquema):
        llamadas.append((sistema, usuario, esquema))
        return respuesta, {"modelo": "modelo-prueba", "segundos": 1.0, "tokens": {}}
    monkeypatch.setattr(ollama_cliente, "chat", chat)
    return llamadas


def decidir(db, acc, intencion="COMPRA", cartera=None, config=None):
    with db.begin() as c:
        return decisor.decidir(c, acc, intencion=intencion, instrumento=INSTRUMENTO, corte=CORTE,
                               datos=datos([100 + i for i in range(60)], ultimo=1000), cartera=cartera or CARTERA,
                               estrategia=strategies.load("murphy"), config=config or CONFIG_OLLAMA,
                               day="2026-12-18", mode="simulacion")


def test_compra_programada_en_el_minimo_con_precios_en_pesos(db, acc, monkeypatch):
    nivel2(monkeypatch, objetivo=950, salida=1100)
    llamadas = modelo(monkeypatch, {"accion": "COMPRAR", "modalidad": "PROGRAMADA", "precio": 9.5, "cantidad": 3,
                                    "lote": None, "motivo": "Compra en el mínimo previsto.", "fundamentos": ["N2"]})
    r = decidir(db, acc)
    assert (r["accion"], r["precio_limite"], r["validacion"], r["cantidad_validada"]) == ("COMPRAR", 950, "AJUSTADA", 1)
    assert r["proponente"]["nombre"] == "ollama" and r["propuesta_original"]["ollama"]["modelo"] == "modelo-prueba"
    sistema, usuario, _ = llamadas[0]
    assert "MÁS BAJO" in sistema and "retrocesos" in sistema  # reglas fijas y reglas de la estrategia vigente
    assert usuario["ultimo_precio"] == 10.0 and usuario["proyeccion_nivel_2"][0]["minimo_previsto"] == 9.5
    # la ganancia de la compra se mide contra la salida prevista (11), no contra el mínimo
    assert r["calculos"]["neto_esperado"] == (1100 - 950) - 5 - 6 and r["proyeccion"]["salida_prevista"] == 1100


def test_venta_elige_un_lote_recibido(db, acc, monkeypatch):
    nivel2(monkeypatch, objetivo=1100)
    modelo(monkeypatch, {"accion": "VENDER", "modalidad": "PROGRAMADA", "precio": 11, "cantidad": 2, "lote": "7",
                         "motivo": "Venta en el máximo.", "fundamentos": []})
    r = decidir(db, acc, intencion="VENTA", cartera=LOTES)
    assert (r["accion"], r["precio_limite"], r["propuesta_original"]["lote"]) == ("VENDER", 1100, 7)


@pytest.mark.parametrize("respuesta", [
    {"accion": "VENDER", "modalidad": "INMEDIATA", "precio": None, "cantidad": 1, "lote": None, "motivo": "", "fundamentos": []},
    {"accion": "COMPRAR", "modalidad": "PROGRAMADA", "precio": 950, "cantidad": 1, "lote": None, "motivo": "", "fundamentos": []},
    {"accion": "COMPRAR", "modalidad": None, "precio": 9.5, "cantidad": 1, "lote": None, "motivo": "", "fundamentos": []},
    {"accion": "COMPRAR", "modalidad": "INMEDIATA", "precio": None, "cantidad": 0, "lote": None, "motivo": "", "fundamentos": []},
])
def test_salida_inadmisible_del_modelo_interrumpe(db, acc, monkeypatch, respuesta):
    """I-040: Ollama devuelve una salida inválida → incidencia crítica, el corte se interrumpe (no es una espera)."""
    nivel2(monkeypatch, objetivo=950, salida=1100)
    modelo(monkeypatch, respuesta)
    r = decidir(db, acc)
    assert r["estado"] == "INTERRUMPIDA"
    with db.begin() as c:
        (inc,) = log.query(c, acc, level="3", kind="INCIDENCIA")
    assert inc["code"] == "PROPONENTE_FALLO" and inc["severity"] == "CRITICA"


def test_venta_con_lote_inexistente_interrumpe(db, acc, monkeypatch):
    nivel2(monkeypatch, objetivo=1100)
    modelo(monkeypatch, {"accion": "VENDER", "modalidad": "PROGRAMADA", "precio": 11, "cantidad": 1, "lote": 99,
                         "motivo": "x", "fundamentos": []})
    assert decidir(db, acc, intencion="VENTA", cartera=LOTES)["estado"] == "INTERRUMPIDA"


def test_esperar_y_sin_objetivo_no_se_consulta(db, acc, monkeypatch):
    nivel2(monkeypatch, objetivo=950, salida=1100)
    modelo(monkeypatch, {"accion": "ESPERAR", "modalidad": None, "precio": None, "cantidad": 0, "lote": None,
                         "motivo": "Todavía lejos del mínimo.", "fundamentos": []})
    r = decidir(db, acc)
    assert (r["estado"], r["accion"], r["motivo"]) == ("DECIDIDA", "ESPERAR", "Todavía lejos del mínimo.")
    nivel2(monkeypatch, objetivo=None, salida=1100)
    llamadas = modelo(monkeypatch, None)
    assert decidir(db, acc)["estado"] == "NO_EVALUABLE" and llamadas == []


def test_propuesta_precalculada_se_usa_solo_si_la_cartera_no_cambio(db, acc, monkeypatch):
    nivel2(monkeypatch, objetivo=1100)
    llamadas = modelo(monkeypatch, {"accion": "ESPERAR", "modalidad": None, "precio": None, "cantidad": 0, "lote": None,
                                    "motivo": "en el momento", "fundamentos": []})
    previa = prop._esperar("precalculada")
    cache = {decisor.clave(INSTRUMENTO["simbolo"], "VENTA", CORTE): (decisor.firma(LOTES), previa, None)}
    token = PRECALCULADAS.set(cache)
    try:
        assert decidir(db, acc, intencion="VENTA", cartera=LOTES)["motivo"] == "precalculada" and llamadas == []
        otra = {**LOTES, "lotes": LOTES["lotes"] + [{"id": 8, "cantidad": 1, "costo": 900}]}
        assert decidir(db, acc, intencion="VENTA", cartera=otra)["motivo"] == "en el momento" and len(llamadas) == 1
    finally:
        PRECALCULADAS.reset(token)


def test_proponente_de_prueba_compra_en_el_minimo_y_no_en_el_pico(db, acc, monkeypatch):
    config = {**CONFIG, "nivel3.proponente": "prueba"}
    nivel2(monkeypatch, objetivo=950, salida=1100)  # precio 1000, por encima del mínimo
    r = decidir(db, acc, config=config)
    assert (r["accion"], r["propuesta_original"]["modalidad"], r["precio_limite"]) == ("COMPRAR", "PROGRAMADA", 950)
    nivel2(monkeypatch, objetivo=950, salida=990)  # después del mínimo no sube por encima del precio
    assert decidir(db, acc, config=config)["accion"] == "ESPERAR"


def test_precalculo_del_motor_incluye_el_nivel_3(db, acc, monkeypatch):
    from backend import simulation
    from backend.store import state
    from backend.worker import ZONE, tick
    settings.save(db, acc, "nivel4.espera_apertura_min", 0, lambda *_: True)
    monkeypatch.setattr(settings, "values", lambda c, account_id=None, _v=settings.values: {
        **_v(c, account_id), "nivel2.interprete": "ollama", "nivel3.proponente": "ollama", "ollama.modelo": "m"})
    llamadas = []

    def chat(config, sistema, usuario, esquema):
        if "intencion" in usuario and "tecnicas" in usuario:  # nivel 2
            llamadas.append("n2")
            p = usuario["ultimo"]["precio"]
            return ({"estado": "COMPLETO", "motivo": None, "escenarios": [{
                "id": "p", "principal": True, "direccion": "ALCISTA", "objetivo_precio": p,
                "recorrido_temporal": [{"hora": usuario["corte"], "precio": p, "tipo": "CORTE"},
                                       {"hora": usuario["corte"][:10] + "T15:00:00-03:00", "precio": round(p * 1.2, 2), "tipo": "EXTREMO"}],
                "momento_objetivo": None, "incertidumbre": "media", "fundamentos": [], "invalidacion": []}]}, {})
        llamadas.append("n3")
        return ({"accion": "COMPRAR", "modalidad": "INMEDIATA", "precio": None, "cantidad": 1, "lote": None,
                 "motivo": "En el mínimo.", "fundamentos": []}, {})
    monkeypatch.setattr(ollama_cliente, "chat", chat)
    real = datetime(2026, 12, 18, 13, 0, tzinfo=ZONE)
    with db.begin() as c:
        run = simulation.start(c, acc, time(10, 30), real, day=datetime(2026, 12, 18).date())
        c.execute(state.insert().values(account_id=acc, paused=False, revision=0))
    cache = simulation.precalcular(db, acc, "2026-12-18 10:30", run["id"])
    assert llamadas.count("n2") == 5 and llamadas.count("n3") == 5
    token = PRECALCULADAS.set(cache)
    try:
        tick(db, real, acc)
    finally:
        PRECALCULADAS.reset(token)
    assert len(llamadas) == 10  # el corte usó lo precalculado de ambos niveles
    with db.begin() as c:
        compras = [d for d in log.query(c, acc, level="3", kind="DECISION") if d["detail"]["accion"] == "COMPRAR"]
    assert len(compras) == 5


def test_rueda_nueva_no_espera_la_preparacion_de_la_vieja(db, acc, monkeypatch):
    """Roberto (20/12): tras «Nueva simulación» a las 10:35 la pantalla quedó vacía varios minutos."""
    from backend import simulation
    from backend.store import sim_cuts, state
    settings.save(db, acc, "nivel4.espera_apertura_min", 10, lambda *_: True)
    monkeypatch.setattr(settings, "values", lambda c, account_id=None, _v=settings.values: {
        **_v(c, account_id), "nivel2.interprete": "ollama", "ollama.modelo": "m"})
    real = datetime(2026, 12, 18, 13, 0, tzinfo=simulation.ZONE)
    with db.begin() as c:
        c.execute(state.insert().values(account_id=acc, paused=False, revision=0))
        vieja = simulation.start(c, acc, time(11, 0), real, day=datetime(2026, 12, 18).date())
        nueva = simulation.start(c, acc, time(10, 35), real, day=datetime(2026, 12, 18).date())
        # antes de las 10:40 no se decide: el primer corte se arma al instante, sin Ollama
        assert c.scalar(sa.select(sim_cuts.c.stamp).where(sim_cuts.c.run_id == nueva["id"])) == "2026-12-18 10:35"
    monkeypatch.setattr(ollama_cliente, "chat", lambda *a: pytest.fail("no debe consultar para una rueda vieja"))
    assert simulation.precalcular(db, acc, "2026-12-18 11:10", vieja["id"]) == {}


def test_al_modelo_no_le_llegan_saldo_costos_ni_limites(db, acc, monkeypatch):
    """Decisión 89 (titular): el dinero lo controla Python; la IA no recibe saldo, costos ni cantidad máxima."""
    nivel2(monkeypatch, objetivo=950, salida=1100)
    llamadas = modelo(monkeypatch, {"accion": "ESPERAR", "modalidad": None, "precio": None, "cantidad": 0, "lote": None,
                                    "motivo": "x", "fundamentos": []})
    decidir(db, acc)
    texto = str(llamadas[0][1])
    assert not any(k in texto for k in ("saldo", "costos", "cantidad_maxima"))
