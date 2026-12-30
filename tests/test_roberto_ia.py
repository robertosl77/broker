"""«Roberto IA» (decisión 190): espera que caiga y rebote, vuelve a comprar más abajo y vende cada lote por separado, sin perder."""

from datetime import date

import pytest

from backend import settings, strategies
from backend.nivel3 import proponente_python
from backend.nivel4 import controles
from scripts import ver_semanas

RIA = strategies.load("roberto_ia")
CONFIG = {d[0]: d[4] for d in settings.DEFINITIONS} | {"nivel3.ganancia_minima_operacion": 5000, "nivel3.ganancia_minima_otro_dia": None}  # una sola ganancia mínima
DIA = "2026-12-23"
AYER = 1_000_000  # $ 10.000
SEMANAS = (("2026-12-11", 1_600_000), ("2026-12-18", 800_000))  # el valle llega hasta $ 10.640


def costo(precio):
    return precio + round(precio * CONFIG["nivel3.comision_compra_pct"] / 100)


def lote(i, precio, abierto=f"{DIA} 11:00"):
    return {"id": i, "cantidad": 1, "costo": costo(precio), "abierto": abierto}


def en_venta(x, limite=1_200_000):
    return {"id": 90 + x["id"], "lado": "VENTA", "tipo": "PROGRAMADA", "limite": limite, "cantidad": 1, "lote": x}


def decidir(precios, intencion="COMPRA", lotes=(), pendientes=(), saldo=10_000_000, previsto=None, revision=None, semanas=SEMANAS, **config):
    datos = {"intradiaria": {"barras": [{"c": p} for p in precios]}, "anual": {"marco": "1D", "barras": [
        *({"t": d, "c": c} for d, c in semanas), {"t": "2026-12-22", "c": AYER}]}}
    escenario = {"principal": True, "direccion": "BAJISTA", "objetivo_precio": previsto or precios[-1]}
    return proponente_python.proponer({
        "intencion": intencion, "ultimo": precios[-1], "corte": f"{DIA}T13:00:00-03:00", "proyeccion": {"escenarios": [escenario]},
        "lotes": list(lotes), "cartera": {"saldo_disponible": saldo, "ordenes_pendientes": list(pendientes)}, "datos": datos,
        "config": {**CONFIG, **{k.replace("__", "."): v for k, v in config.items()}}, "estrategia": RIA, "revision": revision})


# --- compra

@pytest.mark.parametrize("precios, texto", [
    ([990_000, 960_000], "precio más bajo"),           # cayó 4 %
    ([990_000, 940_000], "puede seguir bajando"),      # cayó 6 %, pero está en el mínimo
    ([990_000, 940_000, 944_000], "puede seguir bajando"),  # rebotó 0,4 %
    ([990_000, 940_000, 960_000], "precio más bajo"),  # rebotó de más: ya no está barata
])
def test_espera_el_menor_precio(precios, texto):
    p = decidir(precios)
    assert p["accion"] == "ESPERAR" and texto in p["motivo"]


def test_compra_una_accion_cuando_cayo_y_empezo_a_subir():
    p = decidir([990_000, 940_000, 945_000], nivel3__cantidad_maxima_compra=10)  # con dirección bajista
    assert (p["accion"], p["modalidad"], p["precio"], p["cantidad"]) == ("COMPRAR", "INMEDIATA", 945_000, 1)


def test_la_caida_se_mide_desde_lo_mas_alto_de_hoy_si_subio():
    precios = [1_000_000, 1_100_000, 1_030_000, 1_040_000]
    assert decidir(precios)["accion"] == "COMPRAR"
    assert decidir(precios[2:])["accion"] == "ESPERAR"


def test_vuelve_a_comprar_solo_si_cae_otro_tanto_debajo_de_la_mas_barata():
    lotes = [lote(1, 945_000), lote(2, 990_000)]
    assert "más barata" in decidir([950_000, 900_000, 905_000], lotes=lotes)["motivo"]
    assert decidir([950_000, 880_000, 890_000], lotes=lotes)["accion"] == "COMPRAR"
    # los lotes que ya tienen su venta puesta también cuentan
    assert decidir([950_000, 900_000, 905_000], pendientes=[en_venta(x) for x in lotes])["accion"] == "ESPERAR"


def test_no_hay_tope_por_empresa_y_el_limite_es_el_saldo():
    lotes = [lote(i, 945_000 + 50_000 * i) for i in range(30)]
    bajo = [950_000, 880_000, 890_000]
    assert decidir(bajo, lotes=lotes)["accion"] == "COMPRAR"
    assert decidir(bajo, lotes=lotes, saldo=costo(890_000))["accion"] == "COMPRAR"
    assert "saldo" in decidir(bajo, lotes=lotes, saldo=costo(890_000) - 1)["motivo"]


def test_los_porcentajes_salen_de_parametros():
    precios = [990_000, 960_000, 962_000]
    assert decidir(precios)["accion"] == "ESPERAR"
    assert decidir(precios, roberto__caida_pct=3, roberto__rebote_pct=0.1)["accion"] == "COMPRAR"
    assert "Parámetros" in decidir(precios, roberto__caida_pct=None)["motivo"]


def test_solo_compra_en_la_parte_baja_de_la_semana():
    precios = [990_000, 940_000, 945_000]
    alta = (("2026-12-11", 700_000), ("2026-12-18", 900_000))  # de $ 7.000 a $ 10.000: el 33 % es $ 7.990
    p = decidir(precios, semanas=alta)
    assert p["accion"] == "ESPERAR" and "alto para la semana" in p["motivo"] and "7.990" in p["motivo"]
    assert decidir(precios, semanas=alta, roberto__valle_pct=82)["accion"] == "COMPRAR"
    assert decidir(precios, semanas=alta, roberto__valle_pct=81)["accion"] == "ESPERAR"
    assert decidir(precios, semanas=alta, roberto__valle_pct=100)["accion"] == "COMPRAR"  # apagado
    assert "Parámetros" in decidir(precios, roberto__valle_pct=None)["motivo"]


def test_el_valle_no_mira_el_dia_ni_semanas_viejas():
    precios = [990_000, 940_000, 945_000]
    assert "cierres semanales" in decidir(precios, semanas=())["motivo"]  # una sola semana no alcanza
    futuro = (*SEMANAS, (DIA, 100_000))  # el cierre de hoy no se conoce al decidir
    assert decidir(precios, semanas=futuro)["accion"] == "COMPRAR"
    vieja = (("2026-01-09", 100_000), *SEMANAS)
    assert decidir(precios, semanas=vieja, roberto__valle_semanas=52)["accion"] == "ESPERAR"
    assert decidir(precios, semanas=vieja, roberto__valle_semanas=3)["accion"] == "COMPRAR"


def test_una_compra_pendiente_se_cancela_si_el_precio_se_fue():
    orden = {"id": 5, "lado": "COMPRA", "tipo": "INMEDIATA", "limite": None, "cantidad": 1, "reservado": 0}
    assert decidir([990_000, 940_000, 945_000], pendientes=[orden])["accion"] == "ESPERAR"
    assert decidir([990_000, 940_000, 945_000], pendientes=[orden], revision=orden)["accion"] == "MANTENER"
    assert decidir([990_000, 940_000, 970_000], pendientes=[orden], revision=orden)["accion"] == "CANCELAR"


# --- venta

@pytest.mark.parametrize("abierto", [f"{DIA} 11:00", "2026-12-15 11:00"])
@pytest.mark.parametrize("precio", [124_500, 945_000, 3_012_345])
def test_el_limite_de_venta_es_el_menor_que_pasa_los_controles(precio, abierto):
    x = lote(1, precio, abierto)
    p = decidir([precio], "VENTA", [x])
    assert (p["accion"], p["modalidad"]) == ("VENDER", "PROGRAMADA")
    def controlar(limite):
        return controles.controlar({**p, "precio": limite}, {"lotes": [x], "saldo": 0, "dia": DIA, "delta_por_unidad": 5000}, CONFIG)
    assert controlar(p["precio"])["calculos"]["neto_esperado"] >= 5000 and controlar(p["precio"])["validacion"] == "APROBADA"
    assert controlar(p["precio"] - 2)["vetos"][0]["codigo"] == "DELTA_INSUFICIENTE"


def test_vende_mas_arriba_si_el_nivel_2_preve_mas():
    assert decidir([945_000], "VENTA", [lote(1, 945_000)], previsto=1_000_000)["precio"] == 1_000_000
    assert decidir([1_010_000], "VENTA", [lote(1, 945_000)], previsto=1_000_000)["precio"] == 1_010_000


def test_cada_lote_se_vende_solo_y_primero_el_mas_barato():
    caro, barato = lote(1, 990_000), lote(2, 900_000)
    p = decidir([920_000], "VENTA", [caro, barato])
    assert (p["lote"], p["cantidad"]) == (2, 1) and p["precio"] < costo(990_000)
    q = decidir([920_000], "VENTA", [caro], pendientes=[en_venta(barato)])
    assert q["lote"] == 1 and q["precio"] > costo(990_000) + 5000


def test_respeta_una_ganancia_minima_mayor_y_nunca_baja_de_50_pesos():
    base = decidir([945_000], "VENTA", [lote(1, 945_000)])["precio"]
    assert decidir([945_000], "VENTA", [lote(1, 945_000)], nivel3__ganancia_minima_operacion=20_000)["precio"] > base
    assert decidir([945_000], "VENTA", [lote(1, 945_000)], nivel3__ganancia_minima_operacion=0)["precio"] == base


# --- varias ruedas con el corte completo de Broker

def test_una_semana_compra_de_a_una_y_nunca_venden_perdiendo(minimo_unico):
    r = ver_semanas.simular(1, "roberto_ia", 3, date(2026, 1, 5))
    vendidas = [o for o in r["operaciones"] if not o["abierta"]]
    assert vendidas and all(o["resultado"] >= 5000 for o in vendidas)
    assert all(o["cantidad"] == 1 for o in r["operaciones"])
    abiertas = {}
    for o in sorted(r["operaciones"], key=lambda o: o["compra"]):
        for previa in abiertas.setdefault(o["simbolo"], []):
            if not previa["venta"] or previa["venta"] > o["compra"]:  # seguía sin vender: compró al menos ~5 % más abajo
                assert o["precio_compra"] <= previa["precio_compra"] * 0.965
        abiertas[o["simbolo"]].append(o)
