"""Intérprete Python del nivel 2 y proponente Python del nivel 3 (decisiones 120 y 124).

Murphy lleva solo reglas de Murphy; los agregados se prueban acá con sus parámetros. Las reglas de «Roberto IA» están en
test_roberto_ia.py."""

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

CARPETA = Path(__file__).resolve().parent.parent / "docs/estrategias"
ESTRATEGIA, ROBERTO_IA = (json.loads((CARPETA / f"{n}.json").read_text(encoding="utf-8")) for n in ("murphy", "roberto_ia"))
MURPHY, RIA = (e["configuracion"]["parametros"] for e in (ESTRATEGIA, ROBERTO_IA))
OPCIONALES = {**MURPHY, "compra_en_lateral": True, "comisiones_en_beneficio_riesgo": True, "agregado_maximo_del_ultimo_lote": 0.5}
SIN_TOPE = {k: v for k, v in MURPHY.items() if k != "salida_dentro_de_la_rueda"}  # las reglas del libro solas (sin la propuesta 192)
AGREGADOS = {*OPCIONALES, *RIA} - set(MURPHY)
CONFIG = {d[0]: d[4] for d in settings.DEFINITIONS}
CORTE = "2026-12-18T13:00:00" + ZONA


def barras(precios, desde="10:30"):
    h, m = map(int, desde.split(":"))
    out = []
    for i, p in enumerate(precios):
        t = h * 60 + m + 5 * i
        out.append({"t": f"2026-12-18T{t // 60:02d}:{t % 60:02d}:00{ZONA}", "c": p, "v": 1000})
    return out


def entrada(intencion, tecnicas, precios, corte=CORTE, config=CONFIG, parametros=MURPHY):
    datos = {"ultimo": {"precio": precios[-1], "hora": corte}, "intradiaria": {"marco": "5min", "barras": barras(precios)},
             "anual": {"marco": "1D", "barras": []}}
    return {"intencion": intencion, "horizonte": "INTRADIA", "corte": corte, "instrumento": {"simbolo": "X"},
            "ultimo": datos["ultimo"], "tecnicas": tecnicas, "datos": datos, "config": config,
            "parametros": parametros}


ZIGZAG = [100000 + (300 if i % 2 else -300) for i in range(31)]  # 31 barras hasta las 13:00, volatilidad ~0,6 %


def sr(niveles):
    return {"tecnica": "soporte_resistencia", "marco": "5min",
            "resultado": {"niveles": [{"valor": v, "toques": 2} for v in niveles]}}


def tendencia(valor, marco="1D"):
    return {"tecnica": "tendencia", "marco": marco, "resultado": {"tendencia": valor}}


def test_murphy_no_lleva_agregados_y_roberto_ia_es_un_borrador():
    assert {"objetivo_por_volatilidad", "acciones_por_compra", "compra_en_lateral"} <= AGREGADOS and not AGREGADOS & set(MURPHY)
    assert ROBERTO_IA["identificacion"]["estado"] == "BORRADOR" and not ROBERTO_IA["identificacion"]["habilitada"]


@pytest.mark.parametrize("parametros", [MURPHY, RIA], ids=["murphy", "roberto_ia"])
@pytest.mark.parametrize("hora", ["10:40", "11:30", "13:00", "16:00", "17:50"])
def test_respeta_el_contrato_con_el_escenario(hora, parametros):
    stamp = f"2026-12-18 {hora}"
    corte = f"2026-12-18T{hora}:00{ZONA}"
    for asset in scenario.snapshot(stamp, scripted=False)["assets"]:
        datos = datos_nivel1(asset, stamp)
        validas = [r for r in ejecutar_estrategia(ESTRATEGIA, corte, {"simbolo": asset["symbol"]}, datos, CONFIG)
                   if r["estado"] == "VALIDO"]
        for intencion in ("COMPRA", "VENTA"):
            e = {"intencion": intencion, "horizonte": "INTRADIA", "corte": corte, "instrumento": {"simbolo": asset["symbol"]},
                 "ultimo": datos["ultimo"], "tecnicas": validas, "datos": datos, "config": CONFIG,
                 "parametros": parametros}
            salida = interprete.interpretar(e)
            assert contrato.validar_salida(salida, e) is None
            if parametros is MURPHY and salida["estado"] == "INDETERMINADO":
                assert "PR3" in salida["motivo"]  # sin nivel no se inventa un precio
                continue
            esc = salida["escenarios"][0]
            ultimo = datos["ultimo"]["precio"]
            assert esc["objetivo_precio"] <= ultimo if intencion == "COMPRA" else esc["objetivo_precio"] >= ultimo
            assert all(p["hora"] <= f"2026-12-18T18:00:00{ZONA}" for p in esc["recorrido_temporal"])


def test_registrado_y_elegible():
    assert "mecanico" in INTERPRETES and "mecanico" in PROPONENTES
    for clave in ("nivel2.interprete", "nivel3.proponente"):
        assert settings._coerce(settings.BY_KEY[clave][3], "mecanico") == "mecanico"


def test_murphy_compra_en_el_soporte_y_vende_en_la_resistencia_mas_cercanos():
    salida = interprete.interpretar(entrada("COMPRA", [sr([90000, 97000, 104000, 110000])], ZIGZAG, parametros=SIN_TOPE))
    esc = salida["escenarios"][0]
    assert salida["estado"] == "COMPLETO"
    assert esc["objetivo_precio"] == 97000 and salida_prevista(esc) == 104000  # sin límite por volatilidad
    assert esc["precio_invalidacion"] == round(97000 * 0.99)
    assert [p["tipo"] for p in esc["recorrido_temporal"]] == ["CORTE", "MINIMO", "SALIDA"]
    venta = interprete.interpretar(entrada("VENTA", [sr([104000])], ZIGZAG))["escenarios"][0]
    assert venta["objetivo_precio"] == 104000


@pytest.mark.parametrize("intencion, niveles", [("COMPRA", [104000]), ("VENTA", [97000])])
def test_murphy_sin_nivel_no_inventa_un_precio(intencion, niveles):
    salida = interprete.interpretar(entrada(intencion, [sr(niveles)], ZIGZAG))
    assert salida["estado"] == "INDETERMINADO" and "PR3" in salida["motivo"]


def test_murphy_sin_resistencia_no_hay_salida_y_no_se_compra():
    e = entrada("COMPRA", [sr([99000]), tendencia("ALCISTA")], ZIGZAG)
    salida = interprete.interpretar(e)
    assert salida["estado"] == "PARCIAL" and contrato.validar_salida(salida, e) is None
    p = proponer("COMPRA", salida, ultimo=ZIGZAG[-1])
    assert p["accion"] == "ESPERAR" and "objetivo de ganancia" in p["motivo"]


def test_murphy_la_direccion_es_la_tendencia_del_marco_mayor():
    rsi = {"tecnica": "rsi", "marco": "5min", "resultado": {"zona": "SOBRECOMPRA", "rsi": 80}}
    assert interprete.direccion([tendencia("ALCISTA"), tendencia("BAJISTA", "5min"), rsi])[0] == "ALCISTA"
    assert interprete.direccion([tendencia("BAJISTA", "1W"), tendencia("ALCISTA")])[0] == "BAJISTA"
    assert interprete.direccion([tendencia("LATERAL"), tendencia("ALCISTA", "5min")])[0] == "NEUTRA"
    assert interprete.direccion([tendencia("ALCISTA", "5min")])[0] == "INDETERMINADA"


def test_roberto_ia_limita_los_niveles_al_alcance():
    esc = interprete.interpretar(entrada("COMPRA", [sr([98000, 99500, 101000])], ZIGZAG, parametros=RIA))["escenarios"][0]
    assert esc["objetivo_precio"] == 99500 and salida_prevista(esc) == 101000
    lejos = interprete.interpretar(entrada("COMPRA", [sr([50000])], ZIGZAG, parametros=RIA))["escenarios"][0]
    assert lejos["objetivo_precio"] > 50000 and "volatilidad" in lejos["fundamentos"][0]
    sin = interprete.interpretar(entrada("VENTA", [tendencia("LATERAL")], ZIGZAG, parametros=RIA))["escenarios"][0]
    assert sin["objetivo_precio"] > 100300 and "volatilidad" in sin["fundamentos"][0]


def test_roberto_ia_suma_senales_netas():
    alcista = [tendencia("ALCISTA"), tendencia("ALCISTA", "5min"),
               {"tecnica": "rsi", "marco": "5min", "resultado": {"zona": "SOBRECOMPRA", "rsi": 80}}]
    assert interprete.direccion(alcista, 2)[0] == "NEUTRA"  # +2 -1: el RSI advierte (P3)
    assert interprete.direccion(alcista[:2], 2)[0] == "ALCISTA"
    assert interprete.direccion([tendencia("BAJISTA"), tendencia("BAJISTA", "5min")], 2)[0] == "BAJISTA"


def test_indeterminado_sin_barras_o_con_la_rueda_cerrada():
    assert interprete.interpretar(entrada("COMPRA", [sr([99000])], ZIGZAG[:3]))["estado"] == "INDETERMINADO"
    cerrado = entrada("COMPRA", [sr([99000])], ZIGZAG, corte="2026-12-18T18:00:00" + ZONA)
    assert interprete.interpretar(cerrado)["estado"] == "INDETERMINADO"


# ---------------------------------------------------------------------------------------------------------
# Proponente

def proyeccion(objetivo, direccion="ALCISTA", salida=None, stop=None):
    rec = [{"hora": CORTE, "precio": 100000, "tipo": "CORTE"}, {"hora": CORTE, "precio": objetivo, "tipo": "MINIMO"}]
    if salida:
        rec.append({"hora": CORTE, "precio": salida, "tipo": "SALIDA"})
    return {"escenarios": [{"principal": True, "direccion": direccion, "objetivo_precio": objetivo,
                            "recorrido_temporal": rec, "precio_invalidacion": stop, "fundamentos": []}]}


def proponer(intencion, proy, lotes=(), ultimo=100000, pendientes=(), parametros=MURPHY, config=CONFIG):
    esc = proy["escenarios"][0]
    estrategia = {"configuracion": {"parametros": parametros}}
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
    (proyeccion(99000, "NEUTRA", 104000, 98800), "D1"),
    (proyeccion(99000, salida=101000, stop=98000), "R1"),
    (proyeccion(99000, salida=104000, stop=None), "R2"),
])
def test_compra_espera_por_las_reglas(proy, texto):
    p = proponer("COMPRA", proy)
    assert p["accion"] == "ESPERAR" and texto in p["motivo"]


def test_murphy_no_descuenta_comisiones_en_r1_salvo_que_la_estrategia_lo_pida():
    justo = proyeccion(99000, salida=99600, stop=98800)  # gana 600 y arriesga 200: 3 a 1 en precios
    assert proponer("COMPRA", justo)["accion"] == "COMPRAR"
    con = proponer("COMPRA", justo, parametros=OPCIONALES)
    assert con["accion"] == "ESPERAR" and "comisiones" in con["motivo"]
    neutra = proyeccion(99000, "NEUTRA", salida=104000, stop=98800)
    assert proponer("COMPRA", neutra, parametros=OPCIONALES)["accion"] == "COMPRAR"


def test_g1_no_agrega_a_perdedoras_y_reduce_el_tamano():
    perdedor = [{"id": 1, "cantidad": 4, "costo": 4 * 101000}]
    proy = proyeccion(99000, salida=104000, stop=98800)
    assert proponer("COMPRA", proy, perdedor)["accion"] == "ESPERAR"
    ganador = [{"id": 1, "cantidad": 4, "costo": 4 * 95000}]
    config = {**CONFIG, "nivel3.cantidad_maxima_compra": 10}
    assert proponer("COMPRA", proy, ganador, config=config)["cantidad"] == 3  # menos que el último lote
    assert proponer("COMPRA", proy, ganador, config=config, parametros=OPCIONALES)["cantidad"] == 2  # la mitad


def test_g1_cuenta_el_lote_que_ya_tiene_la_venta_programada():
    proy, config = proyeccion(99000, salida=104000, stop=98800), {**CONFIG, "nivel3.cantidad_maxima_compra": 10}
    def venta(cantidad, costo):
        return {"id": 9, "lado": "VENTA", "tipo": "PROGRAMADA", "limite": 104000, "cantidad": cantidad,
                "lote": {"id": 1, "cantidad": cantidad, "costo": cantidad * costo}}
    p = proponer("COMPRA", proy, pendientes=[venta(4, 101000)], config=config)
    assert p["accion"] == "ESPERAR" and "G1" in p["motivo"]  # en pérdida
    assert proponer("COMPRA", proy, pendientes=[venta(1, 95000)], config=config)["accion"] == "ESPERAR"  # no hay menos que 1
    libre = [{"id": 1, "cantidad": 2, "costo": 2 * 95000}]  # parte libre y parte en venta: es un solo lote de 4
    assert proponer("COMPRA", proy, libre, pendientes=[venta(2, 95000)], config=config)["cantidad"] == 3
    assert proponer("COMPRA", proy, config=config)["accion"] == "COMPRAR"  # ya vendido: puede volver a comprar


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
    assert all(p["result"] in ("COMPLETO", "PARCIAL", "INDETERMINADO") for p in proyecciones)


# --- decisión 134

def test_con_la_tendencia_rota_o_el_rsi_en_contra_no_se_compra():
    def con(rota=False, divergencia=None):
        t = {"tecnica": "tendencia", "marco": "1D", "resultado": {"tendencia": "ALCISTA", "rota": rota}}
        r = {"tecnica": "rsi", "marco": "1D", "resultado": {"rsi": 60, "zona": "NEUTRAL", "divergencia": divergencia}}
        e = entrada("COMPRA", [t, r, sr([99000, 110000])], ZIGZAG)
        salida = interprete.interpretar(e)
        assert contrato.validar_salida(salida, e) is None
        return salida["escenarios"][0], proponer("COMPRA", salida)
    escenario, propuesta = con()
    assert escenario["direccion"] == "ALCISTA" and propuesta["accion"] == "COMPRAR"
    for caso, texto in (({"rota": True}, "la rompió"), ({"divergencia": "BAJISTA"}, "RSI")):
        escenario, propuesta = con(**caso)
        assert escenario["direccion"] == "NEUTRA" and propuesta["accion"] == "ESPERAR" and texto in propuesta["motivo"]


def test_g1_mira_el_precio_de_la_compra_programada_y_no_el_de_ahora():
    config = {**CONFIG, "nivel3.cantidad_maxima_compra": 10}
    proy = proyeccion(98000, salida=120000, stop=97000)
    assert "quedaría en pérdida" in proponer("COMPRA", proy, [{"id": 1, "cantidad": 5, "costo": 5 * 99000}], config=config)["motivo"]
    assert proponer("COMPRA", proy, [{"id": 1, "cantidad": 5, "costo": 5 * 97500}], config=config)["accion"] == "COMPRAR"


@pytest.mark.parametrize("ultimo, soporte, resistencia, pasaba", [
    (1798000, 1795500, 2051472, True),  # AVGO, 24/12/2026 a las 12:20: 14,3 a 1 con una resistencia a 14 %
    (3032000, 3022700, 3202000, True),  # AAPL, el mismo día, con un máximo anterior como resistencia
    (100000, 99500, 100900, False),     # la resistencia está cerca: ya no pasaba
])
def test_el_3_a_1_se_mide_con_una_salida_alcanzable_en_la_rueda(ultimo, soporte, resistencia, pasaba):
    """Propuesta 192: si la resistencia no está al alcance, la salida es lo que el precio suele subir desde la compra hasta el cierre."""
    precios = [round(ultimo * (1 + (0.001 if i % 2 else -0.001))) for i in range(30)] + [ultimo]
    tecnicas = [tendencia("ALCISTA"), sr([soporte, resistencia])]
    antes, ahora = (interprete.interpretar(entrada("COMPRA", tecnicas, precios, parametros=p)) for p in (SIN_TOPE, MURPHY))
    a, b = antes["escenarios"][0], ahora["escenarios"][0]
    assert a["objetivo_precio"] == b["objetivo_precio"] == soporte and a["precio_invalidacion"] == b["precio_invalidacion"]
    assert salida_prevista(a) == resistencia and soporte < salida_prevista(b) <= resistencia
    assert b["recorrido_temporal"][1]["hora"] < b["recorrido_temporal"][2]["hora"]  # se vende después de comprar
    assert (proponer("COMPRA", antes, ultimo=ultimo, parametros=SIN_TOPE)["accion"] == "COMPRAR") is pasaba
    p = proponer("COMPRA", ahora, ultimo=ultimo)
    assert p["accion"] == "ESPERAR" and "R1" in p["motivo"]
    if pasaba:
        assert "criterio de Broker" in " ".join(b["fundamentos"]) and "queda más lejos" in " ".join(b["fundamentos"])


def test_con_mucha_volatilidad_el_3_a_1_se_puede_cumplir_en_la_rueda():
    precios = [round(100000 * (1 + (0.006 if i % 2 else -0.006))) for i in range(30)] + [100000]
    ahora = interprete.interpretar(entrada("COMPRA", [tendencia("ALCISTA"), sr([99800, 115000])], precios))
    assert salida_prevista(ahora["escenarios"][0]) < 115000 and proponer("COMPRA", ahora)["accion"] == "COMPRAR"


def test_un_maximo_anterior_cuenta_como_resistencia_mas_debil():
    suelto = {**sr([99000]), "resultado": {**sr([99000])["resultado"], "sueltos": [{"valor": 101500, "toques": 1}]}}
    precios = ZIGZAG[:-1] + [100000]
    sin, con = (interprete.interpretar(entrada("COMPRA", [tendencia("ALCISTA"), t], precios)) for t in (sr([99000]), suelto))
    assert sin["estado"] == "PARCIAL" and con["estado"] == "COMPLETO" and salida_prevista(con["escenarios"][0]) == 101500
    assert "1 toque: nivel más débil" in " ".join(con["escenarios"][0]["fundamentos"])


@pytest.mark.parametrize("papel, compra", [("RESISTENCIA", False), ("SOPORTE", True), (None, True)])
def test_no_compra_apoyada_en_un_techo_que_apenas_paso(papel, compra):
    """Propuesta 193. AVGO, 24/12/2026 a las 14:30: compraba en 18.000, la línea de los máximos, con el precio en 18.040."""
    precios = [1796000 + (2000 if i % 2 else -2000) for i in range(30)] + [1804000]
    niveles = [{"valor": v, "toques": 2, "ultimo_toque": CORTE, **({"rol": r} if papel else {})}
               for v, r in ((1792700, "SOPORTE"), (1800000, papel), (2051472, "RESISTENCIA"))]
    tecnica = {**sr([]), "resultado": {**sr([])["resultado"], "niveles": niveles}}
    salida = interprete.interpretar(entrada("COMPRA", [tendencia("ALCISTA"), tecnica], precios, parametros=SIN_TOPE))
    assert salida["escenarios"][0]["objetivo_precio"] == (1800000 if compra else 1792700)
    assert (proponer("COMPRA", salida, ultimo=1804000, parametros=SIN_TOPE)["accion"] == "COMPRAR") is compra
    if not compra:
        assert "todavía no superó con claridad" in salida["motivo"]
