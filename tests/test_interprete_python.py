"""Intérprete Python del nivel 2 y proponente Python del nivel 3 (decisión 120)."""

import json
from pathlib import Path

import pytest

from backend import scenario, settings
from backend.nivel1.ejecutor import ejecutar_estrategia
from backend.nivel2 import contrato
from backend.nivel2 import python as interprete
from backend.nivel2.interprete import INTERPRETES
from backend.nivel3.proponente import PROPONENTES, salida_prevista
from backend.simulation_inputs import ZONA, datos_nivel1

ESTRATEGIA = json.loads((Path(__file__).resolve().parent.parent / "docs/estrategias/murphy.json").read_text(encoding="utf-8"))
CONFIG = {d[0]: d[4] for d in settings.DEFINITIONS}
CORTE = "2026-12-18T13:00:00" + ZONA


def barras(precios, desde="10:30"):
    h, m = map(int, desde.split(":"))
    out = []
    for i, p in enumerate(precios):
        t = h * 60 + m + 5 * i
        out.append({"t": f"2026-12-18T{t // 60:02d}:{t % 60:02d}:00{ZONA}", "c": p, "v": 1000})
    return out


def entrada(intencion, tecnicas, precios, corte=CORTE, config=CONFIG):
    datos = {"ultimo": {"precio": precios[-1], "hora": corte}, "intradiaria": {"marco": "5min", "barras": barras(precios)},
             "anual": {"marco": "1D", "barras": []}}
    return {"intencion": intencion, "horizonte": "INTRADIA", "corte": corte, "instrumento": {"simbolo": "X"},
            "ultimo": datos["ultimo"], "tecnicas": tecnicas, "datos": datos, "config": config}


ZIGZAG = [100000 + (300 if i % 2 else -300) for i in range(31)]  # 31 barras hasta las 13:00, volatilidad ~0,6 %


def sr(niveles):
    return {"tecnica": "soporte_resistencia", "marco": "5min",
            "resultado": {"niveles": [{"valor": v, "toques": 2} for v in niveles]}}


def tendencia(valor, marco="1D"):
    return {"tecnica": "tendencia", "marco": marco, "resultado": {"tendencia": valor}}


@pytest.mark.parametrize("hora", ["10:40", "11:30", "13:00", "16:00"])
def test_respeta_el_contrato_con_el_escenario(hora):
    stamp = f"2026-12-18 {hora}"
    corte = f"2026-12-18T{hora}:00{ZONA}"
    for asset in scenario.snapshot(stamp, scripted=False)["assets"]:
        datos = datos_nivel1(asset, stamp)
        validas = [r for r in ejecutar_estrategia(ESTRATEGIA, corte, {"simbolo": asset["symbol"]}, datos, CONFIG)
                   if r["estado"] == "VALIDO"]
        for intencion in ("COMPRA", "VENTA"):
            e = {"intencion": intencion, "horizonte": "INTRADIA", "corte": corte, "instrumento": {"simbolo": asset["symbol"]},
                 "ultimo": datos["ultimo"], "tecnicas": validas, "datos": datos, "config": CONFIG}
            salida = interprete.interpretar(e)
            assert contrato.validar_salida(salida, e) is None
            esc = salida["escenarios"][0]
            ultimo = datos["ultimo"]["precio"]
            assert esc["objetivo_precio"] <= ultimo if intencion == "COMPRA" else esc["objetivo_precio"] >= ultimo
            assert all(p["hora"] <= f"2026-12-18T16:30:00{ZONA}" for p in esc["recorrido_temporal"])


def test_registrado_y_elegible():
    assert "mecanico" in INTERPRETES and "mecanico" in PROPONENTES
    for clave in ("nivel2.interprete", "nivel3.proponente"):
        assert settings._coerce(settings.BY_KEY[clave][3], "mecanico") == "mecanico"


def test_compra_en_el_soporte_mas_cercano_al_alcance():
    salida = interprete.interpretar(entrada("COMPRA", [sr([98000, 99500, 101000])], ZIGZAG))
    esc = salida["escenarios"][0]
    assert salida["estado"] == "COMPLETO"
    assert esc["objetivo_precio"] == 99500
    assert esc["precio_invalidacion"] == round(99500 * 0.99)
    tipos = [p["tipo"] for p in esc["recorrido_temporal"]]
    assert tipos == ["CORTE", "MINIMO", "SALIDA"]
    assert salida_prevista(esc) == 101000  # rebote hasta la resistencia al alcance


def test_venta_en_la_resistencia_y_sin_niveles_el_extremo_estadistico():
    venta = interprete.interpretar(entrada("VENTA", [sr([101000])], ZIGZAG))["escenarios"][0]
    assert venta["objetivo_precio"] == 101000
    sin = interprete.interpretar(entrada("VENTA", [tendencia("LATERAL")], ZIGZAG))["escenarios"][0]
    assert sin["objetivo_precio"] > 100300 and "volatilidad" in sin["fundamentos"][0]


def test_nivel_fuera_de_alcance_no_se_usa():
    esc = interprete.interpretar(entrada("COMPRA", [sr([50000])], ZIGZAG))["escenarios"][0]
    assert esc["objetivo_precio"] > 50000


def test_direccion_por_senales_netas():
    alcista = [tendencia("ALCISTA"), tendencia("ALCISTA", "5min"),
               {"tecnica": "rsi", "marco": "5min", "resultado": {"zona": "SOBRECOMPRA", "rsi": 80}}]
    assert interprete.direccion(alcista)[0] == "NEUTRA"  # +2 -1: el RSI advierte (P3)
    assert interprete.direccion(alcista[:2])[0] == "ALCISTA"
    assert interprete.direccion([tendencia("BAJISTA"), tendencia("BAJISTA", "5min")])[0] == "BAJISTA"


def test_indeterminado_sin_barras_o_con_la_rueda_cerrada():
    assert interprete.interpretar(entrada("COMPRA", [sr([99000])], ZIGZAG[:3]))["estado"] == "INDETERMINADO"
    cerrado = entrada("COMPRA", [sr([99000])], ZIGZAG, corte="2026-12-18T16:30:00" + ZONA)
    assert interprete.interpretar(cerrado)["estado"] == "INDETERMINADO"


# ---------------------------------------------------------------------------------------------------------
# Proponente

def proyeccion(objetivo, direccion="NEUTRA", salida=None, stop=None):
    rec = [{"hora": CORTE, "precio": 100000, "tipo": "CORTE"}, {"hora": CORTE, "precio": objetivo, "tipo": "MINIMO"}]
    if salida:
        rec.append({"hora": CORTE, "precio": salida, "tipo": "SALIDA"})
    return {"escenarios": [{"principal": True, "direccion": direccion, "objetivo_precio": objetivo,
                            "recorrido_temporal": rec, "precio_invalidacion": stop, "fundamentos": []}]}


def proponer(intencion, proy, lotes=(), ultimo=100000, pendientes=(), ratio=3, config=CONFIG):
    esc = proy["escenarios"][0]
    estrategia = {"configuracion": {"parametros": {"ratio_beneficio_riesgo_minimo": ratio}}}
    return PROPONENTES["mecanico"][0]({
        "intencion": intencion, "ultimo": ultimo, "proyeccion": proy, "lotes": list(lotes),
        "salida_prevista": salida_prevista(esc), "estrategia": estrategia, "config": config,
        "cartera": {"saldo_disponible": 10**9, "ordenes_pendientes": list(pendientes)}})


def test_compra_programada_en_el_minimo_con_beneficio_riesgo_suficiente():
    p = proponer("COMPRA", proyeccion(99000, salida=104000, stop=98800))
    assert (p["accion"], p["modalidad"], p["precio"]) == ("COMPRAR", "PROGRAMADA", 99000)
    assert p["cantidad"] == CONFIG["nivel3.cantidad_maxima_compra"]


def test_compra_inmediata_si_el_precio_ya_esta_en_el_minimo():
    p = proponer("COMPRA", proyeccion(100000, salida=105000, stop=99800))
    assert (p["accion"], p["modalidad"], p["precio"]) == ("COMPRAR", "INMEDIATA", 100000)


@pytest.mark.parametrize("proy, texto", [
    (proyeccion(99000, "BAJISTA", 104000, 98800), "bajista"),
    (proyeccion(99000, salida=99500, stop=98800), "comisiones"),
    (proyeccion(99000, salida=101000, stop=98000), "R1"),
    (proyeccion(99000, salida=104000, stop=None), "R2"),
])
def test_compra_espera_por_las_reglas(proy, texto):
    p = proponer("COMPRA", proy)
    assert p["accion"] == "ESPERAR" and texto in p["motivo"]


def test_g1_no_agrega_a_perdedoras_y_reduce_el_tamano():
    perdedor = [{"id": 1, "cantidad": 4, "costo": 4 * 101000}]
    assert proponer("COMPRA", proyeccion(99000, salida=104000, stop=98800), perdedor)["accion"] == "ESPERAR"
    ganador = [{"id": 1, "cantidad": 4, "costo": 4 * 95000}]
    config = {**CONFIG, "nivel3.cantidad_maxima_compra": 10}
    assert proponer("COMPRA", proyeccion(99000, salida=104000, stop=98800), ganador, config=config)["cantidad"] == 2


def test_venta_elige_el_lote_mas_barato():
    lotes = [{"id": 1, "cantidad": 1, "costo": 99000}, {"id": 2, "cantidad": 3, "costo": 3 * 90000}]
    p = proponer("VENTA", proyeccion(102000), lotes)
    assert (p["accion"], p["modalidad"], p["precio"], p["lote"], p["cantidad"]) == ("VENDER", "PROGRAMADA", 102000, 2, 3)
    assert proponer("VENTA", proyeccion(102000))["accion"] == "ESPERAR"


def test_revision_mantiene_si_el_cambio_es_insignificante():
    orden = {"id": 7, "lado": "COMPRA", "tipo": "PROGRAMADA", "limite": 99100, "cantidad": 1}
    proy = proyeccion(99000, salida=104000, stop=98800)
    base = {"intencion": "COMPRA", "ultimo": 100000, "proyeccion": proy, "lotes": [], "revision": orden,
            "salida_prevista": 104000, "config": CONFIG,
            "estrategia": {"configuracion": {"parametros": {"ratio_beneficio_riesgo_minimo": 3}}},
            "cartera": {"saldo_disponible": 10**9, "ordenes_pendientes": [orden]}}
    assert PROPONENTES["mecanico"][0](base)["accion"] == "MANTENER"
    lejos = {**base, "revision": {**orden, "limite": 97000}}
    assert PROPONENTES["mecanico"][0](lejos)["accion"] == "MODIFICAR"


# ---------------------------------------------------------------------------------------------------------
# Rueda simulada completa con los dos niveles en Python: sin IA, sin precálculo y sin cortes interrumpidos

def test_rueda_simulada_con_python_en_ambos_niveles(db, monkeypatch):
    from datetime import datetime, time

    from backend import central_log as log
    from backend import simulation, store
    from backend.store import accounts, state
    from backend.worker import ZONE, tick

    store.initialize(db)
    with db.begin() as c:
        c.execute(accounts.insert().values(id="acc1", google_sub="acc1", email="a@example.test"))
    settings.save(db, "acc1", "nivel4.espera_apertura_min", 0, lambda *_: True)
    monkeypatch.setattr(settings, "values", lambda c, account_id=None, _v=settings.values: {
        **_v(c, account_id), "nivel2.interprete": "mecanico", "nivel3.proponente": "mecanico"})
    real = datetime(2026, 12, 18, 13, 0, tzinfo=ZONE)
    with db.begin() as c:
        simulation.start(c, "acc1", time(10, 30), real, day=datetime(2026, 12, 18).date())
        c.execute(state.insert().values(account_id="acc1", paused=False, revision=0))
    tick(db, real, "acc1")
    with db.begin() as c:
        decisiones = log.query(c, "acc1", level="3", kind="DECISION")
        proyecciones = log.query(c, "acc1", level="2", kind=log.RESULTADO)
    assert decisiones and all(d["result"] != "INTERRUMPIDA" for d in decisiones)
    assert all(p["detail"]["interprete"]["nombre"] == "mecanico" for p in proyecciones)
    assert all(p["result"] in ("COMPLETO", "PARCIAL") for p in proyecciones)
