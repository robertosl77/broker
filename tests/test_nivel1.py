"""Nivel 1: contrato común y primera técnica (medias móviles). Datos ficticios."""

import json
from datetime import date, timedelta
from pathlib import Path

from backend import scenario
from backend.nivel1 import ejecutor, registro
from backend.simulation_inputs import datos_nivel1

CORTE = "2026-12-18T11:20:00-03:00"
INSTRUMENTO = {"simbolo": "EDN", "moneda": "ARS"}


def datos(cierres, ultimo=1000, dia_final=date(2026, 12, 17)):
    n = len(cierres)
    barras = [{"t": (dia_final - timedelta(days=n - 1 - i)).isoformat(), "c": c} for i, c in enumerate(cierres)]
    return {
        "ultimo": {"precio": ultimo, "hora": CORTE},
        "anual": {"marco": "1D", "normalizada": True, "version": "t", "barras": barras},
        "intradiaria": {"marco": "5min", "barras": []},
        "grafo": None,
    }


def pedir(parametros, d, marco="1D", tecnica="medias_moviles"):
    sol = {"tecnica": tecnica, "parametros": parametros, "corte": CORTE, "instrumento": INSTRUMENTO, "datos": d}
    return ejecutor.ejecutar(sol, marco)


def test_medias_moviles_calcula_posicion_y_orden():
    r = pedir({"periodos": [2, 4]}, datos([100, 200, 300, 400], ultimo=1000))
    assert r["estado"] == "VALIDO" and r["motivo"] is None
    assert r["incidencia"] is False and r["codigo"] is None
    assert r["resultado"]["medias"] == [{"periodo": 2, "valor": 350}, {"periodo": 4, "valor": 250}]
    assert r["resultado"]["posicion"][0] == {"periodo": 2, "relacion": "ARRIBA", "distancia_pct": 185.71}
    assert r["resultado"]["orden"] == "CORTA_SOBRE_LARGA"
    assert r["cobertura"] == {"marco": "1D", "requeridas": 4, "disponibles": 4, "desde": "2026-12-14", "hasta": "2026-12-17"}
    json.dumps(r)


def test_sin_parametro_se_omite_sin_inventar_valor_por_defecto():
    r = pedir({}, datos([100] * 60))
    assert r["estado"] == "OMITIDO" and "periodos" in r["motivo"] and r["resultado"] is None
    assert r["incidencia"] and r["codigo"] == "PARAMETRO_AUSENTE"


def test_cobertura_insuficiente_se_omite_con_motivo_y_cobertura():
    r = pedir({"periodos": [20, 50]}, datos([100] * 30))
    assert r["estado"] == "OMITIDO" and "50" in r["motivo"] and "30" in r["motivo"]
    assert r["cobertura"]["disponibles"] == 30 and r["cobertura"]["requeridas"] == 50
    assert r["incidencia"] and r["codigo"] == "COBERTURA_INSUFICIENTE"


def test_nunca_usa_informacion_posterior_al_corte():
    d = datos([100, 100, 100, 100])
    d["anual"]["barras"].append({"t": "2026-12-18", "c": 99999})  # el día del corte no está cerrado
    d["anual"]["barras"].append({"t": "2026-12-19", "c": 99999})
    r = pedir({"periodos": [4]}, d)
    assert r["resultado"]["medias"] == [{"periodo": 4, "valor": 100}]


def test_sin_ultimo_valor_se_omite():
    d = datos([100] * 5)
    d["ultimo"] = None
    assert pedir({"periodos": [3]}, d)["estado"] == "OMITIDO"


def test_tecnica_no_registrada_y_marco_no_admitido_se_omiten():
    r = pedir({}, datos([1]), tecnica="rsi")
    assert r["estado"] == "OMITIDO" and r["codigo"] == "TECNICA_NO_REGISTRADA"
    r = pedir({"periodos": [2]}, datos([1, 2]), marco="5min")
    assert r["estado"] == "OMITIDO" and "marco" in r["motivo"]


def test_fallo_interno_no_detiene_y_se_informa(monkeypatch):
    def roto(*a, **k):
        raise ZeroDivisionError("división")

    monkeypatch.setattr(registro.TECNICAS["medias_moviles"], "calcular", roto)
    r = pedir({"periodos": [2]}, datos([1, 2]))
    assert r["estado"] == "FALLIDO" and "ZeroDivisionError" in r["motivo"]
    assert r["incidencia"] and r["codigo"] == "ERROR_INTERNO"


def test_estrategia_murphy_ejecuta_lo_que_declara():
    ruta = Path(__file__).resolve().parents[1] / "docs" / "estrategias" / "murphy.json"
    estrategia = json.loads(ruta.read_text(encoding="utf-8"))
    salida = ejecutor.ejecutar_estrategia(estrategia, CORTE, INSTRUMENTO, datos([100 + i for i in range(60)], 200))
    por_tecnica = {(r["tecnica"], r["marco"]): r for r in salida}
    assert por_tecnica[("medias_moviles", "1D")]["estado"] == "VALIDO"
    assert por_tecnica[("medias_moviles", "1D")]["parametros"] == {"periodos": [20, 50]}
    assert por_tecnica[("rsi", "1D")]["estado"] == "OMITIDO"  # aún no implementada
    assert len(salida) == sum(len(t["marcos"]) for t in estrategia["nivel_1"]["tecnicas"])


def test_mismo_formato_con_el_escenario_simulado():
    snap = scenario.snapshot("2026-12-18 11:20")
    edn = next(a for a in snap["assets"] if a["symbol"] == "EDN")
    d = datos_nivel1(edn, "2026-12-18 11:20")
    assert d["ultimo"]["precio"] == edn["prices"][-1]
    assert d["intradiaria"]["barras"][0]["t"] == "2026-12-18T10:30:00-03:00"
    assert len(d["anual"]["barras"]) == 249 and d["anual"]["barras"][-1]["t"] < "2026-12-18"
    r = pedir({"periodos": [20, 50]}, d)
    assert r["estado"] == "VALIDO" and r["resultado"]["ultimo"] == edn["prices"][-1]
    assert [m["periodo"] for m in r["resultado"]["medias"]] == [20, 50]
