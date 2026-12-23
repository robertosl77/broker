"""Gráfico semanal (decisión 180): lo que se ve es lo que usa el nivel 1."""

from datetime import date, timedelta
from math import sin

from backend import semanal
from backend.nivel1 import ejecutor
from backend.simulation_inputs import datos_nivel1

STAMP = "2026-12-23 12:00"  # miércoles
CONFIG = {"tecnica.tendencia.ventana": 5, "tecnica.tendencia.cantidad": 2, "tecnica.soporte_resistencia.tolerancia_pct": 1}


def empresa(ruedas, precio=lambda i: round(100_000 + 60 * i + 9_000 * sin(i / 14))):
    dias, d = [], date(2026, 12, 23)
    while len(dias) < ruedas:
        d -= timedelta(days=1)
        if d.weekday() < 5:
            dias.insert(0, d.isoformat())
    cierres = [precio(i) for i in range(ruedas)]
    corte = max(0, ruedas - 249)
    return {"symbol": "EDN", "prices": [500_000], "volume": [1], "annual": [*cierres[corte:], 500_000], "annual_dates": dias[corte:],
            "older_closes": [[d, c] for d, c in zip(dias[:corte], cierres[:corte])]}


def test_misma_tendencia_que_el_nivel_1():
    a = empresa(1200)
    w = semanal.de_empresa(a, STAMP, CONFIG)
    r = ejecutor.ejecutar({"tecnica": "tendencia", "corte": "2026-12-23T12:00:00-03:00", "datos": datos_nivel1(a, STAMP), "instrumento": {},
                           "parametros": {"ventana": 5, "cantidad": 2, "tolerancia_pct": 1}}, "1W")["resultado"]
    assert w["trend"]["kind"] == r["tendencia"].lower() and w["trend"]["broken"] == r["rota"]
    assert [w["closes"][i] for i in w["trend"]["highs"]] == [p["c"] for p in r["maximos"]]
    assert [w["days"][i] for i in w["trend"]["lows"]] == [p["t"][:10] for p in r["minimos"]]
    assert 235 < len(w["closes"]) < 245


def test_un_punto_por_semana_sin_el_precio_de_hoy():
    w = semanal.de_empresa(empresa(60), STAMP, CONFIG)
    assert w["days"][-2:] == ["2026-12-18", "2026-12-22"]  # el viernes y, de la semana en curso, el último día cerrado
    assert 500_000 not in w["closes"]


def test_con_poca_historia_se_ve_la_curva_y_se_dice_que_falta():
    w = semanal.de_empresa(empresa(40), STAMP, CONFIG)
    assert w["trend"] is None and "Hacen falta" in w["reason"] and len(w["closes"]) >= 8


def test_no_cambia_el_corte_guardado_ni_se_rompe_sin_empresas():
    a = empresa(300)
    data = {"assets": [a, {"symbol": "X", "prices": [], "annual": []}]}
    visto = semanal.agregar(data, STAMP, CONFIG)
    assert "weekly" in visto["assets"][0] and "weekly" not in a and "weekly" not in visto["assets"][1]
    assert semanal.agregar({"old": True}, STAMP, CONFIG) == {"old": True}
