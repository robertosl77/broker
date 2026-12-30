"""Estrategia de Larry Connors, borrador (decisión 130): técnicas, compra en la caída, venta en el rebote sin perder, plazo corto y
varias ruedas seguidas."""

from datetime import date, datetime, timedelta

import pytest
from test_news_cycle import setup as news_setup  # noqa: F401

from backend import scenario, settings, strategies
from backend.nivel1.contrato import MARCO_DATOS
from backend.nivel1.ejecutor import ejecutar
from backend.nivel1.registro import TECNICAS
from backend.nivel2 import contrato
from backend.nivel2.proyector import calcular
from backend.nivel3 import proponente_python
from backend.nivel4 import autorizador, controles
from scripts import ver_semanas
from scripts.ver_jornada import simular as jornada

CONNORS = strategies.load("connors")
CONFIG = {d[0]: d[4] for d in settings.DEFINITIONS} | {"nivel2.interprete": "mecanico", "nivel3.proponente": "mecanico"} | {"nivel3.ganancia_minima_operacion": 5000, "nivel3.ganancia_minima_otro_dia": None}  # una sola ganancia mínima
DIA = "2026-12-21"
# 210 cierres que suben de 8.000 a 10.090 y un retroceso de cinco días: ayer cerró en 10.000, su mínimo de 10 días
SUBE = [8000 + 10 * i for i in range(210)]
CAE = [*SUBE, 10080, 10060, 10040, 10020, 10000]


def datos(precio, anual=CAE, hora="12:00"):
    previo = date.fromisoformat(DIA) - timedelta(days=len(anual))
    t = f"{DIA}T{hora}:00-03:00"
    return {"ultimo": {"precio": precio, "hora": t}, "intradiaria": {"marco": "5min", "barras": [{"t": t, "c": precio, "v": 100}]},
            "anual": {"marco": "1D", "barras": [{"t": (previo + timedelta(days=i)).isoformat(), "c": c, "v": 9000}
                                                for i, c in enumerate(anual)]}}


def tecnica(nombre, parametros, precio, anual=CAE):
    r = ejecutar({"tecnica": nombre, "parametros": parametros, "corte": f"{DIA}T12:00:00-03:00", "datos": datos(precio, anual)}, "1D")
    return r["resultado"] or r["codigo"]


def leer(precio, intencion="COMPRA", anual=CAE, hora="12:00", config=CONFIG):
    sol = {"intencion": intencion, "horizonte": "INTRADIA", "corte": f"{DIA}T{hora}:00-03:00", "instrumento": {"simbolo": "X"},
           "datos": datos(precio, anual, hora), "estrategia": CONNORS}
    salida, motivo, _ = calcular(sol, config)
    assert motivo is None and contrato.validar_salida(salida, sol) is None
    return salida


def decidir(precio, intencion="COMPRA", anual=CAE, hora="12:00", lotes=(), pendientes=(), saldo=10_000_000, revision=None):
    return proponente_python.proponer({
        "intencion": intencion, "ultimo": precio, "corte": f"{DIA}T{hora}:00-03:00", "proyeccion": leer(precio, intencion, anual, hora),
        "lotes": list(lotes), "cartera": {"saldo_disponible": saldo, "lotes": list(lotes), "ordenes_pendientes": list(pendientes)},
        "config": CONFIG, "estrategia": CONNORS, "revision": revision})


def lote(costo, abierto="2026-12-15 12:00", **k):
    return {"id": 1, "cantidad": 1, "costo": costo, "abierto": abierto, **k}


# --- nivel 1

def test_caida_dia():
    p = {"dias": 10, "caida_pct": 5}
    r = tecnica("caida_dia", p, 9600)
    assert (r["cierre_anterior"], r["en_minimo"], r["limite"], r["alcanzada"], r["variacion_pct"]) == (10000, True, 9500, False, -4)
    assert tecnica("caida_dia", p, 9500)["alcanzada"]
    assert not tecnica("caida_dia", p, 9500, [*CAE, 10010])["en_minimo"]
    assert tecnica("caida_dia", p, 9500, CAE[:9]) == "COBERTURA_INSUFICIENTE"
    assert tecnica("caida_dia", {"dias": 10}, 9500) == "PARAMETRO_AUSENTE"


def test_media_de_salida_cuenta_el_precio_de_hoy_como_cierre():
    r = tecnica("media_salida", {"dias": 5}, 10100)  # cierres 10060, 10040, 10020 y 10000
    assert (r["nivel"], r["valor"], r["posicion"]) == (10030, 10044, "ARRIBA")
    assert tecnica("media_salida", {"dias": 5}, 10029)["posicion"] == "ABAJO"
    assert tecnica("media_salida", {}, 10100) == "PARAMETRO_AUSENTE"


# --- compra

def test_compra_programada_en_la_caida_e_inmediata_si_ya_cayo():
    r = decidir(9800)
    assert (r["accion"], r["modalidad"], r["precio"]) == ("COMPRAR", "PROGRAMADA", 9500)
    r = decidir(9450)
    assert (r["accion"], r["modalidad"], r["precio"]) == ("COMPRAR", "INMEDIATA", 9450)


@pytest.mark.parametrize("cambios, motivo", [
    ({"anual": [*CAE, 10010]}, "Ayer no cerró en su mínimo de 10 días"),
    ({"anual": [20000 - 10 * i for i in range(215)]}, "por debajo de su media de 200 días"),
    ({"lotes": [lote(11000)]}, "Ya hay una compra de esta empresa sin vender"),
    ({"pendientes": [{"id": 9, "lado": "COMPRA"}]}, "Ya hay una compra pendiente"),
    ({"saldo": 5000}, "No alcanza el saldo"),
])
def test_cuando_no_compra(cambios, motivo):
    r = decidir(9400, **cambios)
    assert r["accion"] == "ESPERAR" and motivo in r["motivo"]


def test_la_caida_se_cambia_desde_parametros():
    assert leer(9800, config=CONFIG | {"tecnica.caida_dia.caida_pct": 3})["escenarios"][0]["objetivo_precio"] == 9700


def test_no_inventa_precio_de_venta_ni_horario_ni_stop():
    e = leer(9800)["escenarios"][0]
    assert [p["tipo"] for p in e["recorrido_temporal"]] == ["CORTE"] and e["momento_objetivo"] is None
    assert "precio_invalidacion" not in e and "stop" not in decidir(9800)


# --- venta

def test_vende_solo_cerca_del_cierre_y_arriba_de_la_media_de_5_dias():
    barato = [lote(9000)]
    assert "desde las 17:40" in decidir(10100, "VENTA", hora="15:00", lotes=barato)["motivo"]
    assert "Todavía no rebotó" in decidir(10020, "VENTA", hora="17:40", lotes=barato)["motivo"]
    r = decidir(10100, "VENTA", hora="17:40", lotes=barato)
    assert (r["accion"], r["modalidad"], r["precio"], r["lote"]) == ("VENDER", "PROGRAMADA", 10100, 1)


def test_nunca_vende_perdiendo_aunque_no_haya_ganancia_minima():
    assert "sería perdiendo" in decidir(10100, "VENTA", hora="17:40", lotes=[lote(10050)])["motivo"]  # la comisión come la diferencia
    assert decidir(10100, "VENTA", hora="17:40", lotes=[lote(10030)])["accion"] == "VENDER"
    # y la ganancia mínima de Roberto sigue rigiendo en los controles
    r = decidir(10100, "VENTA", hora="17:40", lotes=[lote(10030)])
    v = controles.controlar(r, {"saldo": 0, "lotes": [lote(10030)], "objetivo": 10100, "dia": DIA}, CONFIG)
    assert v["vetos"][0]["codigo"] == "DELTA_INSUFICIENTE"


def test_no_hay_ventas_obligadas_por_mucho_que_baje():
    assert autorizador.salida_del_autor(CONNORS, [lote(20000, stop=9000)], 5000, f"{DIA}T17:50:00-03:00")[0] is None


def test_revision_de_ordenes_pendientes():
    compra = {"id": 7, "lado": "COMPRA", "tipo": "PROGRAMADA", "cantidad": 1, "limite": 9500}
    assert decidir(9700, revision=compra, pendientes=[compra])["accion"] == "MANTENER"
    assert decidir(9450, revision=compra, pendientes=[compra])["accion"] == "MANTENER"
    venta = {"id": 8, "lado": "VENTA", "tipo": "PROGRAMADA", "cantidad": 1, "limite": 10200, "lote": lote(9000)}

    def revisar(precio, orden=venta):
        return decidir(precio, "VENTA", hora="17:50", revision=orden, pendientes=[orden])
    r = revisar(10100)
    assert (r["accion"], r["precio"]) == ("MODIFICAR", 10100)  # sigue siendo rebote: acompaña al precio
    assert revisar(10020)["accion"] == "CANCELAR"  # dejó de estar arriba de la media
    assert revisar(10100, venta | {"lote": lote(10060)})["accion"] == "MANTENER"  # bajarla sería vender perdiendo


# --- simulación

def test_cada_simulacion_trae_una_accion_en_caida_que_no_esta_en_juego():
    assert scenario.en_caida(DIA, 0) == {}
    for curva in range(1, 30):
        (simbolo, salto), = scenario.en_caida(DIA, curva).items()
        assert simbolo not in scenario.en_juego(DIA, curva) and -.02 < salto < 0
        anual = next(a["annual"] for a in scenario.snapshot(f"{DIA} 18:00", scripted=False, curva=curva)["assets"] if a["symbol"] == simbolo)
        assert anual[-2] == min(anual[-11:-1]) and anual[-2] > sum(anual[-201:-1]) / 200


def test_jornadas_compra_la_caida_y_la_conserva():
    compradas = 0
    for curva in range(1, 7):
        for e in jornada(date.fromisoformat(DIA), "connors", curva=curva)["empresas"]:
            for o in e["ordenes"]:
                previos = e["anual"][-11:-1]
                assert o["lado"] == "Compra" and previos[-1] == min(previos[-10:]) and o["precio"] <= round(previos[-1] * .95)
                compradas += bool(o["ejecuciones"])
    assert compradas


def test_varias_ruedas_compra_conserva_y_vende_otro_dia_sin_perder(minimo_unico):
    r = ver_semanas.simular(3, curva=2)
    assert r == ver_semanas.simular(3, curva=2)  # misma curva, mismos precios
    vendidas = [o for o in r["operaciones"] if not o["abierta"]]
    assert vendidas and all(o["resultado"] >= 5000 * o["cantidad"] and o["ruedas"] >= 1 and o["venta"][11:] >= "17:40" for o in vendidas)
    pagina = ver_semanas.reporte(r)
    assert "Connors (borrador)" in pagina and vendidas[0]["simbolo"] in pagina


def test_los_precios_de_un_dia_siguen_a_los_del_anterior():
    cierres, ruedas = ver_semanas.precios_al_azar("X", 100000, 30, 1)
    previos = [cierres[-1], *(r[0][-1] for r in ruedas)]
    assert all(abs(r[0][0] / p - 1) < .06 for r, p in zip(ruedas, previos, strict=False))
    assert [d.weekday() for d in ver_semanas.dias_habiles(date(2026, 1, 2), 3)] == [4, 0, 1]
    assert datetime.fromisoformat(ver_semanas.simular(1, curva=1)["hasta"]).weekday() == 4


# --- elección

@pytest.fixture
def api(news_setup, monkeypatch):  # noqa: F811
    monkeypatch.setenv("BROKER_AI_ADMIN_EMAILS", "approved@example.test")
    return news_setup[3]


def test_se_elige_a_corto_plazo_y_se_ve_que_es_un_borrador(api):
    por_id = {s["id"]: s for s in api.get("/api/strategies").json()["available"]}
    assert "borrador" in por_id["connors"]["autor"]
    assert [(p["id"], p["recomendado"], p["disponible"]) for p in por_id["connors"]["plazos"]] == [("CORTO", True, True)]
    assert not any(p["disponible"] for p in por_id["murphy"]["plazos"] if p["id"] != "INTRADIA")  # sigue en la versión 2

    def elegir(**k):
        return api.post("/api/strategies/activate", json=k)
    assert elegir(id="connors", horizon="INTRADIA").status_code == 400
    r = elegir(id="connors", horizon="CORTO").json()
    assert (r["active"]["id"], r["active"]["horizon"]) == ("connors", "CORTO")


def test_la_estrategia_solo_declara_tecnicas_registradas_y_con_parametros_editables():
    for t in CONNORS["nivel_1"]["tecnicas"]:
        assert set(t["marcos"]) <= set(TECNICAS[t["modulo_ref"]].MARCOS) & set(MARCO_DATOS)
        for k, v in t["parametros"].items():
            assert CONFIG[f"tecnica.{t['id']}.{k}"] == v
    assert "BORRADOR" in CONNORS["validacion"]["pendientes"][0]
