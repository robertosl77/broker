"""Decisión 282: cada decisión dice con qué técnica se tomó, con cualquier autor, y la calibración compara a todos por técnica."""

import pytest
import test_aziz
import test_connors
import test_elder
import test_roberto_ia

from backend import tecnica
from backend.iol import por_tecnica
from backend.nivel2 import python as murphy
from backend.nivel3 import salidas
from backend.nivel3.proponente import _esperar


def nombre(p):
    return p["tecnica"]["nombre"], p["tecnica"]["tipo"]


def test_elder_dice_que_pantalla_decidio():
    a = test_elder.asset()
    assert nombre(test_elder.decidir(a)) == ("Triple pantalla con Estocástico lento", "TECNICA")
    assert nombre(test_elder.decidir(test_elder.asset(horas=test_elder.BAJA))) == ("Marea de 60 minutos", "TECNICA")
    quieta = test_elder.decidir(test_elder.asset(diez=test_elder.velas_10([])))
    assert quieta["accion"] == "ESPERAR" and nombre(quieta) == ("Estocástico lento de 10 minutos", "TECNICA")
    assert nombre(test_elder.decidir(a, saldo=0)) == ("Saldo disponible", "REGLA")
    from backend.nivel3 import proponente_elder
    assert proponente_elder._por_cantidad({"saldo": {"estado": "CUMPLE"}})["nombre"] == "Riesgo máximo por operación (R1)"
    assert test_elder.decidir(a)["tecnica"]["nivel1"] == ["marea 60min", "estocastico 10min", "barra_previa 10min"]
    assert nombre(test_elder.decidir(a, pendientes=[{"lado": "COMPRA"}])) == ("Compra ya pendiente", "REGLA")


def test_elder_vende_por_el_oscilador_o_por_el_canal_y_se_distingue():
    sube = test_elder.velas_10([[10050, 9990, 10060], [10100, 10040, 10110], [10150, 10090, 10160], [10200, 10140, 10210]])
    p = test_elder.decidir(test_elder.asset((10200,) * 3, diez=sube), "VENTA", [test_elder.lote()])
    assert p["accion"] == "VENDER" and nombre(p) == ("Estocástico lento de 10 minutos", "TECNICA")
    escenario = {"oscilador_principal": "estocastico", "pantallas": {"onda": {"resultado": {"k": 50, "d": 50, "zona": "NEUTRA", "divergencias": []}}}}
    from backend.nivel3 import proponente_elder
    assert proponente_elder._toma_ganancia(escenario)["nombre"] == "Canal de 10 minutos"


def test_aziz_dice_la_jugada_y_su_meta():
    assert nombre(test_aziz.proponer(test_aziz.entrada())) == ("Jugada VWAP", "TECNICA")
    assert nombre(test_aziz.proponer(test_aziz.entrada(meta=10050))) == ("Ganar 2 por cada 1 en riesgo (R1)", "REGLA")
    assert nombre(test_aziz.proponer(test_aziz.entrada("VENTA", lotes=[test_aziz.lote(jugada="E6", meta=10100)]))) == ("Meta de la jugada VWAP", "TECNICA")
    assert nombre(test_aziz.proponer(test_aziz.entrada("VENTA", lotes=[test_aziz.lote()]))) == ("Próximo nivel por encima", "TECNICA")


def test_connors_y_roberto_ia():
    assert nombre(test_connors.decidir(10000)) == ("Caída tras un mínimo de 10 días", "TECNICA")
    r = test_roberto_ia
    assert nombre(r.decidir([990_000, 960_000])) == ("Caída de 5 %", "TECNICA")
    assert nombre(r.decidir([990_000, 940_000])) == ("Rebote de 0,5 %", "TECNICA")
    assert nombre(r.decidir([990_000, 940_000, 945_000])) == ("Caída de 5 % y rebote de 0,5 %", "TECNICA")


@pytest.mark.parametrize("origen, compra, esperado", [
    ("nivel 1D de $ 7.374,80 (2 toques)", True, "Soporte 1D"), ("nivel 5min de $ 10,00 (3 toques)", False, "Resistencia 5min"),
    ("línea de tendencia 1W en $ 10,00", True, "Línea de tendencia 1W"), ("media móvil de 50 días en $ 1.151,92", True, "Media móvil de 50 días"),
    ("objetivo del doble piso 1D en $ 10,00 (altura del patrón, PR1)", False, "Objetivo del doble piso 1D"),
    ("sin soporte al alcance: mínimo probable por volatilidad", True, "Volatilidad")])
def test_murphy_dice_que_nivel_puso_el_precio(origen, compra, esperado):
    marca = murphy._tecnica_del_nivel(origen, compra)
    assert nombre({"tecnica": marca}) == (esperado, "TECNICA") and bool(marca["nivel1"]) == (esperado != "Volatilidad")


def test_las_ventas_obligadas():
    assert salidas._tecnica_de("STOP", test_elder.ELDER, {})["nombre"] == "Stop de la barra de 10 minutos"
    assert salidas._tecnica_de("STOP", test_aziz.AZIZ, {"jugada": "E6"})["nombre"] == "Stop de la jugada VWAP"
    assert salidas._tecnica_de("FIN_DE_RUEDA", test_aziz.AZIZ, {}) == tecnica.regla("Fin de la rueda")


def test_el_limite_de_dinero_no_se_le_atribuye_al_autor():
    pedido = {**_esperar(""), "accion": "VENDER", "tecnica": tecnica.es("Canal de 10 minutos", "canal 10min")}
    frenada = tecnica.de({"propuesta_original": pedido, "vetos": [{"codigo": "DELTA_INSUFICIENTE"}], "estado": "DECIDIDA", "accion": "ESPERAR"})
    assert tecnica.texto(frenada) == "Técnica: Canal de 10 minutos [nivel 1: canal 10min]; la frenó Broker: ganancia mínima"
    retenida = {"codigo": "DELTA_PERDIDA_DIARIA", "tecnica": tecnica.es("Stop", "barra_previa 10min")}
    base = {"propuesta_original": _esperar("", tecnica.es("Marea de 60 minutos")), "salida_retenida": retenida, "vetos": [], "estado": "DECIDIDA", "accion": "ESPERAR"}
    assert tecnica.texto(tecnica.de(base)) == "Técnica: Stop [nivel 1: barra previa 10min]; la frenó Broker: límite de pérdida diaria"
    assert tecnica.texto(tecnica.de({**base, "propuesta_original": pedido, "accion": "VENDER"})) == "Técnica: Canal de 10 minutos [nivel 1: canal 10min]"


def test_lo_que_no_se_sabe_se_dice_y_lo_anterior_queda_vacio():
    ia = {"propuesta_original": _esperar("x"), "vetos": [], "estado": "DECIDIDA", "accion": "ESPERAR"}
    assert tecnica.texto(tecnica.de(ia)) == "Técnica: no informada por el motor"
    assert tecnica.texto(tecnica.de({"propuesta_original": None, "vetos": [], "estado": "NO_EVALUABLE", "accion": None})) == "Técnica: no se pudo evaluar"
    proy = {"insumos": {"usados": [{"tecnica": "marea", "marco": "60min"}], "ausentes": [{"tecnica": "barra_previa", "marco": "10min"}]}}
    sin = tecnica.de({"propuesta_original": None, "vetos": [], "estado": "NO_EVALUABLE", "accion": None}, proy)
    assert tecnica.texto(sin) == "Técnica: no se pudo evaluar [nivel 1: marea 60min; sin resultado: barra previa 10min]"
    assert tecnica.texto(tecnica.es("Caída de 5 %")) == "Técnica: Caída de 5 % [nivel 1: ninguna, mira el precio directo]"
    assert tecnica.texto(None) == "" and tecnica.para_log(None) is None and len(tecnica.para_log(tecnica.es("x" * 60))) == 40


def test_resultado_por_tecnica_cuenta_tambien_lo_que_quedo_sin_vender():
    def orden(side, pair, tec, day="2026-12-22", net=None):
        return {"symbol": "X", "side": side, "pair": pair, "day": day, "technique": tec, "net": net, "fills": [{"qty": 1, "price": 1}]}
    autor = {"hasta": "2026-12-22 18:00", "ordenes": [orden("Compra", 1, "A", "2026-12-21"), orden("Compra", 2, "A"), orden("Compra", 3, "B"),
                                                     orden("Venta", 1, "S", net=5000), orden("Venta", 3, "S", net=-2000)],
             "lotes": [{"symbol": "X", "pair": 2, "day": "2026-12-22", "cost": 1000, "qty": 3}]}
    filas = por_tecnica.resultados(autor, [{"symbol": "X", "prices": [900, 800], "missing": []}], autor["hasta"], "2026-12-22")
    assert {k: (f["vendidas"], f["ganando"], f["neto"], f["abiertas"], f["valor"]) for k, f in filas.items()} == {"A": (1, 1, 5000, 1, -600), "B": (1, 0, -2000, 0, 0)}
    assert por_tecnica._lineas(filas)[0] == "  · Compró con A: 1 venta, 1 ganando, +$ 50; vendió con: S (1). 1 compra sin vender, a precio de ahora −$ 6"


def test_las_esperas_iguales_se_juntan_con_todas_sus_tecnicas():
    def espera(*n1):
        return {"intencion": "COMPRA", "accion": "ESPERAR", "tecnica": {**tecnica.regla("3 a 1", *n1), "freno": None}}
    comprada = {"intencion": "COMPRA", "accion": "COMPRAR", "tecnica": tecnica.es("Soporte 1D")}
    assert por_tecnica._esperas([espera("rsi 1D"), espera("macd 1D"), comprada, {"intencion": "COMPRA", "accion": "ESPERAR"}]) == "Regla: 3 a 1 [nivel 1: rsi 1D, macd 1D] (2)"
