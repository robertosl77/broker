"""Nivel 1: contrato común y primera técnica (medias móviles). Datos ficticios."""

import json
from datetime import date, timedelta
from pathlib import Path

import pytest

from backend import scenario
from backend.nivel1 import ejecutor, registro
from backend.nivel1.tecnicas.tendencia import rol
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
    r = pedir({}, datos([1]), tecnica="triangulos")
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
    assert por_tecnica[("rsi", "1D")]["estado"] == "VALIDO"
    # los umbrales generales de la estrategia (rsi_sobreventa, rsi_sobrecompra) completan la técnica
    assert por_tecnica[("rsi", "1D")]["parametros"] == {"periodo": 14, "sobreventa": 30, "sobrecompra": 70}
    assert por_tecnica[("rsi", "1D")]["resultado"]["zona"] == "SOBRECOMPRA"  # 59 subas seguidas
    assert por_tecnica[("rsi", "5min")]["codigo"] == "COBERTURA_INSUFICIENTE"  # sin barras intradiarias
    assert por_tecnica[("macd", "1D")]["estado"] == "VALIDO"
    assert por_tecnica[("macd", "1D")]["parametros"] == {"rapida": 12, "lenta": 26, "senal": 9}
    assert por_tecnica[("tendencia", "1D")]["codigo"] == "PARAMETRO_AUSENTE"  # la estrategia no lo declara
    assert por_tecnica[("patrones_precio", "1D")]["codigo"] == "PARAMETRO_AUSENTE"
    assert por_tecnica[("soporte_resistencia", "1D")]["codigo"] == "PARAMETRO_AUSENTE"
    assert por_tecnica[("confirmacion_volumen", "1D")]["codigo"] == "PARAMETRO_AUSENTE"  # la estrategia no lo declara


def test_parametros_ajustados_por_el_dueno_mandan():
    ruta = Path(__file__).resolve().parents[1] / "docs" / "estrategias" / "murphy.json"
    estrategia = json.loads(ruta.read_text(encoding="utf-8"))
    config = {"tecnica.rsi.periodo": 5, "tecnica.rsi.sobrecompra": 80, "tecnica.confirmacion_volumen.dias": 3,
              "tecnica.macd.senal": None, "otra.cosa": 1}
    salida = ejecutor.ejecutar_estrategia(estrategia, CORTE, INSTRUMENTO, datos([100 + i for i in range(60)], 200), config)
    por_tecnica = {(r["tecnica"], r["marco"]): r for r in salida}
    assert por_tecnica[("rsi", "1D")]["parametros"] == {"periodo": 5, "sobreventa": 30, "sobrecompra": 80}
    assert por_tecnica[("macd", "1D")]["parametros"] == {"rapida": 12, "lenta": 26, "senal": 9}  # vacío: sigue Murphy
    assert por_tecnica[("confirmacion_volumen", "1D")]["parametros"] == {"dias": 3}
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


def intradia(cierres):
    d = datos([100] * 5)
    d["intradiaria"]["barras"] = [
        {"t": f"2026-12-18T{10 + (30 + 5 * i) // 60:02d}:{(30 + 5 * i) % 60:02d}:00-03:00", "c": c, "v": 1}
        for i, c in enumerate(cierres)
    ]
    return d


def test_rsi_de_wilder_con_valor_conocido():
    # ejemplo de referencia de StockCharts (RSI 14): 70,53 y 66,32 con medias redondeadas; sin redondear, 70,46 y 66,25
    cierres = [4434, 4409, 4415, 4361, 4433, 4483, 4510, 4542, 4584, 4608, 4589, 4603, 4561, 4628, 4628, 4600]
    r = pedir({"periodo": 14}, datos(cierres), tecnica="rsi")
    assert r["estado"] == "VALIDO", r["motivo"]
    assert r["resultado"]["rsi"] == 66.25 and r["resultado"]["rsi_anterior"] == 70.46
    assert r["resultado"]["sentido"] == "BAJA"
    assert r["resultado"]["zona"] is None and r["resultado"]["umbrales"] is None
    assert r["cobertura"]["requeridas"] == 15 and r["cobertura"]["disponibles"] == 16
    json.dumps(r)


def test_rsi_suavizado_sentido_y_zonas():
    sube = [100 + i for i in range(10)] + [109 - 3 * i for i in range(10)]
    r = pedir({"periodo": 5, "sobreventa": 30, "sobrecompra": 70}, datos(sube), tecnica="rsi")
    assert r["resultado"]["zona"] == "SOBREVENTA" and r["resultado"]["sentido"] in ("BAJA", "IGUAL")
    assert r["resultado"]["rsi_anterior"] is not None
    r = pedir({"periodo": 5, "sobreventa": 30, "sobrecompra": 70}, datos([100 + i for i in range(10)]), tecnica="rsi")
    assert r["resultado"]["rsi"] == 100.0 and r["resultado"]["zona"] == "SOBRECOMPRA"


def test_rsi_intradiario_solo_hasta_el_corte():
    cierres = [100 + (i % 3) for i in range(20)]  # 10:30 a 12:05; el corte es 11:20
    r = pedir({"periodo": 5}, intradia(cierres), marco="5min", tecnica="rsi")
    assert r["estado"] == "VALIDO" and r["cobertura"]["hasta"] == "2026-12-18T11:20:00-03:00"
    assert r["cobertura"]["disponibles"] == 11


def test_rsi_omite_sin_inventar():
    assert pedir({}, datos([100] * 30), tecnica="rsi")["codigo"] == "PARAMETRO_AUSENTE"
    assert pedir({"periodo": 14, "sobreventa": 30}, datos([100] * 30), tecnica="rsi")["codigo"] == "PARAMETRO_INVALIDO"
    assert pedir({"periodo": 14, "sobreventa": 70, "sobrecompra": 30}, datos([100] * 30), tecnica="rsi")["codigo"] == "PARAMETRO_INVALIDO"
    r = pedir({"periodo": 14}, datos([100 + i for i in range(10)]), tecnica="rsi")
    assert r["codigo"] == "COBERTURA_INSUFICIENTE" and "15" in r["motivo"] and "10" in r["motivo"]
    assert pedir({"periodo": 3}, datos([100] * 10), tecnica="rsi")["codigo"] == "SIN_VARIACION"


MACD = {"rapida": 12, "lenta": 26, "senal": 9}


def test_macd_en_serie_lineal_da_el_retraso_exacto():
    # en una recta las medias atrasan (n - 1) / 2 pasos: MACD = (25 - 11) / 2 = 7 veces la pendiente
    r = pedir(MACD, datos([10000 + 10 * i for i in range(60)]), tecnica="macd")
    assert r["estado"] == "VALIDO", r["motivo"]
    res = r["resultado"]
    assert (res["macd"], res["macd_senal"], res["histograma"]) == (70, 70, 0)
    assert res["linea_cero"] == "ARRIBA" and res["posicion"] == "EN_SENAL" and res["cruce_senal"] is None
    assert r["cobertura"]["requeridas"] == 34
    json.dumps(r)


def test_macd_detecta_giro_y_cruce_de_la_senal():
    cierres = [10000 + 10 * i for i in range(50)] + [10490 - 40 * i for i in range(1, 6)]
    res = pedir(MACD, datos(cierres), tecnica="macd")["resultado"]
    assert res["posicion"] == "BAJO_SENAL" and res["histograma"] < 0
    # buscar el corte en el que el histograma pasa de positivo a negativo
    cruces = [pedir(MACD, datos(cierres[:n]), tecnica="macd")["resultado"]["cruce_senal"] for n in range(50, 56)]
    assert cruces.count("BAJISTA") == 1 and "ALCISTA" not in cruces


def test_macd_omite_sin_inventar():
    assert pedir({}, datos([100] * 40), tecnica="macd")["codigo"] == "PARAMETRO_AUSENTE"
    malo = {"rapida": 26, "lenta": 12, "senal": 9}
    assert pedir(malo, datos([100] * 40), tecnica="macd")["codigo"] == "PARAMETRO_INVALIDO"
    r = pedir(MACD, datos([100] * 30), tecnica="macd")
    assert r["codigo"] == "COBERTURA_INSUFICIENTE" and "34" in r["motivo"] and "30" in r["motivo"]
    assert pedir(MACD, datos([100] * 40), marco="5min", tecnica="macd")["codigo"] == "MARCO_NO_ADMITIDO"


def con_volumen(cierres, volumenes):
    d = datos(cierres)
    for b, v in zip(d["anual"]["barras"], volumenes, strict=True):
        b["v"] = v
    return d


def test_volumen_confirma_suba_y_baja_y_no_confirma_con_poco_volumen():
    r = pedir({"dias": 3}, con_volumen([100, 101, 102, 103, 110], [10, 10, 10, 10, 40]), tecnica="confirmacion_volumen")
    assert r["estado"] == "VALIDO", r["motivo"]
    res = r["resultado"]
    assert res == {"dias": 3, "volumen": 40, "volumen_promedio": 10, "relacion": 4.0, "sobre_promedio": True,
                   "precio": "SUBE", "confirmacion": "CONFIRMA_SUBA", "hasta": "2026-12-17"}
    assert r["cobertura"]["requeridas"] == 4
    baja = pedir({"dias": 3}, con_volumen([100, 101, 102, 103, 90], [10, 10, 10, 10, 40]), tecnica="confirmacion_volumen")
    assert baja["resultado"]["confirmacion"] == "CONFIRMA_BAJA"
    flojo = pedir({"dias": 3}, con_volumen([100, 101, 102, 103, 110], [10, 10, 10, 10, 5]), tecnica="confirmacion_volumen")
    assert flojo["resultado"]["confirmacion"] == "SIN_CONFIRMACION" and flojo["resultado"]["relacion"] == 0.5


def test_volumen_intradiario_usa_barras_hasta_el_corte():
    d = intradia([100 + i for i in range(20)])
    r = pedir({"barras": 4}, d, marco="5min", tecnica="confirmacion_volumen")
    assert r["estado"] == "VALIDO" and r["resultado"]["hasta"] == "2026-12-18T11:20:00-03:00"
    assert r["resultado"]["barras"] == 4 and r["resultado"]["confirmacion"] == "SIN_CONFIRMACION"  # volumen parejo
    assert pedir({"dias": 4}, d, marco="5min", tecnica="confirmacion_volumen")["codigo"] == "PARAMETRO_AUSENTE"


def test_volumen_omite_sin_inventar():
    assert pedir({}, datos([100] * 30), tecnica="confirmacion_volumen")["codigo"] == "PARAMETRO_AUSENTE"
    assert pedir({"dias": 3}, datos([100] * 30), tecnica="confirmacion_volumen")["codigo"] == "DATOS_AUSENTES"
    r = pedir({"dias": 20}, con_volumen([100] * 5, [1] * 5), tecnica="confirmacion_volumen")
    assert r["codigo"] == "COBERTURA_INSUFICIENTE" and "21" in r["motivo"]
    assert pedir({"dias": 2}, con_volumen([100] * 5, [0] * 5), tecnica="confirmacion_volumen")["codigo"] == "SIN_VOLUMEN"


def zigzag(*tramos, inicio=1000):
    """Cierres que van y vienen: cada tramo es (pasos, salto por paso)."""
    out = [inicio]
    for pasos, salto in tramos:
        out += [out[-1] + salto * (k + 1) for k in range(pasos)]
    return out


def test_tendencia_alcista_bajista_y_lateral():
    sube = zigzag((4, 10), (3, -5), (4, 10), (3, -5), (4, 10), (3, -5), (4, 10))
    r = pedir({"ventana": 2, "cantidad": 2}, datos(sube), tecnica="tendencia")
    assert r["estado"] == "VALIDO", r["motivo"]
    res = r["resultado"]
    assert res["tendencia"] == "ALCISTA" and res["linea_tendencia"] == "soporte"
    assert res["maximos_sentido"] == res["minimos_sentido"] == "SUBEN" and len(res["minimos"]) == 2
    assert res["soporte"]["valor"] > res["minimos"][-1]["c"]  # la línea sigue subiendo hasta el último cierre
    baja = [2 * 1000 - c for c in sube]
    res = pedir({"ventana": 2, "cantidad": 2}, datos(baja), tecnica="tendencia")["resultado"]
    assert res["tendencia"] == "BAJISTA" and res["linea_tendencia"] == "resistencia"
    lado = zigzag((4, 10), (4, -10), (4, 10), (4, -10), (4, 10), (4, -10), (4, 10))
    res = pedir({"ventana": 2, "cantidad": 2}, datos(lado), tecnica="tendencia")["resultado"]
    assert res["tendencia"] == "LATERAL" and res["linea_tendencia"] is None


def test_tendencia_no_confirma_un_maximo_sin_barras_posteriores():
    cierres = [100, 101, 102, 101, 100, 101, 102, 103, 104, 105]  # el último es alto pero no está confirmado
    from backend.nivel1.tecnicas.tendencia import pivotes
    altos, bajos = pivotes(cierres, 2)
    assert altos == [2] and bajos == [4]


def test_tendencia_semanal_agrupa_dias_y_omite_sin_pivotes():
    from backend.nivel1.tecnicas.tendencia import agrupar
    dias = [{"t": t, "c": i} for i, t in enumerate(["2026-12-07", "2026-12-08", "2026-12-14", "2026-12-15", "2026-12-16"])]
    assert [b["t"] for b in agrupar(dias, "1W")] == ["2026-12-08", "2026-12-16"]
    assert [b["t"] for b in agrupar(dias, "1M")] == ["2026-12-16"]
    r = pedir({"ventana": 2, "cantidad": 2}, datos([100 + i for i in range(30)]), marco="1W", tecnica="tendencia")
    assert r["codigo"] == "COBERTURA_INSUFICIENTE" and r["cobertura"]["marco"] == "1W"
    assert pedir({"ventana": 2, "cantidad": 1}, datos([100] * 30), tecnica="tendencia")["codigo"] == "PARAMETRO_AUSENTE"


def test_soporte_y_resistencia_agrupan_toques_y_toman_la_ventana_de_tendencia():
    # rebota dos veces en ~1000 y frena dos veces en ~1100; el último precio queda en el medio
    cierres = zigzag((4, 25), (4, -25), (4, 25), (4, -25), (2, 25), inicio=1000)
    ruta = Path(__file__).resolve().parents[1] / "docs" / "estrategias" / "murphy.json"
    estrategia = json.loads(ruta.read_text(encoding="utf-8"))
    config = {"tecnica.tendencia.ventana": 2, "tecnica.soporte_resistencia.tolerancia_pct": 1.0,
              "tecnica.soporte_resistencia.toques": 2}
    salida = ejecutor.ejecutar_estrategia(estrategia, CORTE, INSTRUMENTO, datos(cierres, ultimo=1050), config)
    r = next(x for x in salida if x["tecnica"] == "soporte_resistencia" and x["marco"] == "1D")
    assert r["parametros"] == {"ventana": 2, "tolerancia_pct": 1.0, "toques": 2, "un_toque": True, "cambio_de_rol": True}
    assert r["estado"] == "VALIDO", r["motivo"]
    res = r["resultado"]
    assert res["soporte"]["valor"] == 1000 and res["soporte"]["toques"] == 2 and res["soporte"]["distancia_pct"] == -4.76
    assert res["resistencia"]["valor"] == 1100 and res["resistencia"]["toques"] == 2
    assert [n["valor"] for n in res["niveles"]] == [1000, 1100]


def test_un_maximo_anterior_se_informa_aparte_y_no_cambia_los_niveles():
    """Propuesta 192: con `un_toque` se suman los extremos con menos toques, solo en 1D y sin tocar lo demás."""
    d = datos(zigzag((6, 25), (6, -10), (3, 5), inicio=1000), ultimo=1100)
    base = {"ventana": 2, "tolerancia_pct": 1, "toques": 2}
    sin, con = (pedir(p, d, tecnica="soporte_resistencia")["resultado"] for p in (base, {**base, "un_toque": True}))
    assert "sueltos" not in sin and {k: v for k, v in con.items() if k != "sueltos"} == sin
    assert sin["resistencia"] is None and any(n["toques"] == 1 and n["valor"] > 1100 for n in con["sueltos"])


@pytest.mark.parametrize("cierres, nace, esperado", [
    ([100, 90, 100.4], "RESISTENCIA", "RESISTENCIA"),      # la pasa por 0,4 %: sigue siendo techo
    ([100, 90, 101.5], "RESISTENCIA", "SOPORTE"),          # la supera con claridad: pasa a ser piso
    ([100, 90, 101.5, 99.5], "RESISTENCIA", "SOPORTE"),    # vuelve apenas por debajo: el piso está a prueba, no roto
    ([100, 90, 101.5, 98], "RESISTENCIA", "RESISTENCIA"),  # lo pierde con claridad: otra vez techo
    ([100, 110, 99.6], "SOPORTE", "SOPORTE"),
    ([100, 110, 98], "SOPORTE", "RESISTENCIA"),
])
def test_un_nivel_cambia_de_papel_solo_con_una_ruptura_clara(cierres, nace, esperado):
    """Propuesta 193 (Murphy, cap. 4), con 1 % de tolerancia."""
    assert rol(cierres, lambda _: 100, 0, nace, 0.01) == esperado


def test_el_papel_se_informa_solo_si_la_estrategia_lo_pide():
    d = datos(zigzag((4, 25), (4, -25), (4, 25), (4, -25), (2, 25), inicio=1000), ultimo=1050)
    base = {"ventana": 2, "tolerancia_pct": 1, "toques": 2}
    sin, con = (pedir(p, d, tecnica="soporte_resistencia")["resultado"] for p in (base, {**base, "cambio_de_rol": True}))
    assert all("rol" not in n for n in sin["niveles"])
    assert [(n["valor"], n["rol"]) for n in con["niveles"]] == [(1000, "SOPORTE"), (1100, "RESISTENCIA")]


def test_soporte_y_resistencia_sin_niveles_y_omisiones():
    r = pedir({"ventana": 2, "tolerancia_pct": 1, "toques": 2}, datos([100 + i for i in range(30)]), tecnica="soporte_resistencia")
    assert r["estado"] == "VALIDO" and r["resultado"]["soporte"] is None and r["resultado"]["niveles"] == []
    assert pedir({"tolerancia_pct": 1, "toques": 2}, datos([100] * 30), tecnica="soporte_resistencia")["codigo"] == "PARAMETRO_AUSENTE"
    r = pedir({"ventana": 5, "tolerancia_pct": 1, "toques": 2}, datos([100] * 5), tecnica="soporte_resistencia")
    assert r["codigo"] == "COBERTURA_INSUFICIENTE"


PATRON = {"ventana": 2, "tolerancia_pct": 1, "ruptura_pct": 1, "cierres": 2}


def test_doble_techo_confirmado_con_objetivo_desde_el_cuello():
    cierres = zigzag((4, 25), (4, -15), (4, 15), (6, -20))  # techos 1100 y 1100, cuello 1040
    r = pedir(PATRON, datos(cierres), tecnica="patrones_precio")
    assert r["estado"] == "VALIDO", r["motivo"]
    p = r["resultado"]["activo"]
    assert (p["tipo"], p["direccion"], p["estado"]) == ("DOBLE_TECHO", "BAJISTA", "CONFIRMADO")
    assert (p["cuello"]["valor"], p["altura"]["valor"], p["objetivo"]["valor"]) == (1040, 60, 980)
    assert p["objetivo_alcanzado"] is True  # la serie termina en 980
    assert [x["c"] for x in p["puntos"]] == [1100, 1040, 1100]
    json.dumps(r)


def test_doble_piso_formandose_hasta_cruzar_el_cuello():
    cierres = zigzag((4, -25), (4, 15), (4, -15), (3, 5), inicio=1100)  # pisos 1000, cuello 1060, sin ruptura
    p = pedir(PATRON, datos(cierres), tecnica="patrones_precio")["resultado"]["activo"]
    assert (p["tipo"], p["direccion"], p["estado"]) == ("DOBLE_PISO", "ALCISTA", "FORMANDO")
    assert p["objetivo"] is None and p["altura"]["valor"] == 60  # decisión 164: sin ruptura confirmada no hay objetivo
    assert p["apto"] is False and p["motivos"] == ["todavía no cruzó el cuello"]


def test_hombro_cabeza_hombro_y_su_invertido():
    cierres = zigzag((4, 20), (4, -10), (4, 20), (4, -20), (4, 10), (6, -20))
    p = pedir(PATRON, datos(cierres), tecnica="patrones_precio")["resultado"]["activo"]
    assert (p["tipo"], p["estado"], p["objetivo"]["valor"]) == ("HCH", "CONFIRMADO", 960)
    assert len(pedir(PATRON, datos(cierres), tecnica="patrones_precio")["resultado"]["patrones"]) == 1  # sin doble piso adentro
    espejo = [2000 - c for c in cierres]
    p = pedir(PATRON, datos(espejo), tecnica="patrones_precio")["resultado"]["activo"]
    assert (p["tipo"], p["direccion"], p["objetivo"]["valor"]) == ("HCH_INVERTIDO", "ALCISTA", 1040)


def test_patron_anulado_si_el_precio_supera_su_extremo_y_omisiones():
    cierres = zigzag((4, 25), (4, -15), (4, 15), (6, 20))  # después del segundo techo sigue subiendo
    r = pedir(PATRON, datos(cierres), tecnica="patrones_precio")
    assert r["estado"] == "VALIDO" and r["resultado"]["activo"] is None
    assert pedir({"ventana": 2}, datos(cierres), tecnica="patrones_precio")["codigo"] == "PARAMETRO_AUSENTE"
    ruta = Path(__file__).resolve().parents[1] / "docs" / "estrategias" / "murphy.json"
    estrategia = json.loads(ruta.read_text(encoding="utf-8"))
    config = {"tecnica.tendencia.ventana": 2, "tecnica.soporte_resistencia.tolerancia_pct": 1.0,
              "tecnica.patrones_precio.ruptura_pct": 1.0, "tecnica.patrones_precio.cierres": 2, "tecnica.confirmacion_volumen.dias": 20}
    salida = ejecutor.ejecutar_estrategia(estrategia, CORTE, INSTRUMENTO, datos(cierres), config)
    r = next(x for x in salida if x["tecnica"] == "patrones_precio" and x["marco"] == "1D")
    assert r["parametros"] == {"ventana": 2, "tolerancia_pct": 1.0, "ruptura_pct": 1.0, "cierres": 2, "dias": 20}


# --- decisión 134: tendencia rota, objetivo fijo desde la ruptura y divergencias

TENDENCIA = {"ventana": 2, "cantidad": 2, "tolerancia_pct": 1}


def rota(*tramos, inicio=1000):
    return pedir(TENDENCIA, datos(zigzag(*tramos, inicio=inicio)), tecnica="tendencia")["resultado"]


def test_una_tendencia_se_rompe_al_perder_el_ultimo_minimo():
    subida = ((4, 20), (3, -10), (4, 20), (3, -10), (4, 20))  # mínimos 1050 y 1100, termina en 1180
    r = rota(*subida)
    assert r["tendencia"] == "ALCISTA" and not r["rota"]
    r = rota(*subida, (2, -45))  # 1090: menos de 1 % debajo de 1100
    assert r["tendencia"] == "ALCISTA" and not r["rota"]
    r = rota(*subida, (2, -50))  # 1080: los máximos y mínimos todavía no lo muestran
    assert r["tendencia"] == "ALCISTA" and r["rota"]
    bajada = [(n, -s) for n, s in subida]
    assert rota(*bajada, (2, 50), inicio=2000)["rota"] and not rota(*bajada, inicio=2000)["rota"]


def test_la_linea_solo_rompe_la_tendencia_si_tiene_tres_toques():
    ciclo = ((4, 30), (4, -20))  # cada ciclo sube 40: los mínimos quedan en línea
    dos, tres = ciclo * 2 + ((4, 30), (2, -57)), ciclo * 3 + ((4, 30), (2, -57))
    for tramos, esperado in ((dos, False), (tres, True)):
        r = rota(*tramos)
        assert r["tendencia"] == "ALCISTA" and r["rota"] is esperado
        assert r["ultimo_cierre"]["valor"] >= r["minimos"][-1]["c"] * .99  # no perdió el último mínimo
        assert r["ultimo_cierre"]["valor"] < r["soporte"]["valor"] * .99


def test_el_objetivo_del_patron_queda_fijo_desde_la_ruptura():
    base = ((4, 20), (4, -10), (4, 20), (4, -15), (4, 7), (5, -20))  # cuello inclinado
    objetivos = {pedir(PATRON, datos(zigzag(*base, *([(n, -1)] if n else []))), tecnica="patrones_precio")["resultado"]["activo"]["objetivo"]["valor"]
                 for n in (0, 1, 2)}
    cuellos = {pedir(PATRON, datos(zigzag(*base, *([(n, -1)] if n else []))), tecnica="patrones_precio")["resultado"]["activo"]["cuello"]["valor"]
               for n in (0, 1, 2)}
    assert len(objetivos) == 1 and len(cuellos) == 3


def test_divergencia_del_rsi():
    from backend.nivel1.tecnicas.rsi import divergencia
    cierres = [100, 101, 110, 104, 103, 105, 112, 108, 107]  # máximos 110 y 112; un solo mínimo confirmado
    def con(a, b):
        valores = [50] * 9
        valores[2], valores[6] = a, b
        return divergencia(cierres, valores, 2, 30, 70)
    assert con(75, 65) == "BAJISTA"
    assert con(75, 80) is None and con(65, 60) is None  # se confirman, o no venía de sobrecompra
    espejo, valores = [200 - c for c in cierres], [50, 50, 25, 50, 50, 50, 35, 50, 50]
    assert divergencia(espejo, valores, 2, 30, 70) == "ALCISTA"
    assert divergencia(cierres, valores, None, 30, 70) is None
