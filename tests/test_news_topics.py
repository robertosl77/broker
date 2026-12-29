"""De qué trata cada nota (decisión 257), con títulos reales del 29/12/2026."""

from pathlib import Path

import pytest

from backend.news_topics import NOMBRES, explicar, tema


@pytest.mark.parametrize(("titulo", "esperado"), [
    ("Paquete bomba en YPF: quién es el detenido y qué se sabe del prófugo que armó el explosivo", "justicia"),
    ("YPF, Shell y Pluspetrol presentaron un RIGI por u$s23.068 millones para producir petróleo en Vaca Muerta", "negocio"),
    ("Sáenz exigió a Transener obras tras el apagón en seis provincias del norte", "servicio"),
    ("El Gobierno postergó hasta febrero el aumento de los impuestos a los combustibles", "regulacion"),
    ("El MSCI Merval y los ADRs cayeron tras el ataque de EEUU a Cuba y el riesgo país rozó los 800 puntos", "mercado"),
    ("Grupo Financiero Galicia (GGAL) Stock Gets Fair Value Trim After Analyst Target Cuts", "opinion"),
    ("What to Expect From United Airlines’ Q4 2026 Earnings Report", "resultados"),
    ("Nvidia CEO Jensen Huang donates shares worth about $126 million to charity", "directivos"),
    ("Banco Macro anunció el pago de un dividendo en efectivo", "dividendo"),
    ("Better Dividend Stock for Retirees: PepsiCo vs. Qualcomm", "opinion"),  # nombra el dividendo, pero no anuncia ninguno
    ("Nike’s CEO Expects 23 Countries to Drive “Approximately 90%” of Growth Through Fiscal 2031. Is That Enough?", "sin_clasificar"),
    ("How your favorite movies made it to the big screen", "sin_clasificar"),
])
def test_tema_por_el_titulo(titulo, esperado):
    assert tema(titulo) == esperado


def test_el_resumen_solo_cuenta_si_el_titulo_no_alcanza():
    assert tema("Novedades de la empresa", "Presentó su balance del tercer trimestre") == "resultados"
    assert tema("Allanaron un local", "Presentó su balance del tercer trimestre") == "justicia"


def test_explica_que_palabras_decidieron_y_cuales_otras_coincidian():
    assert explicar("El Gobierno prorroga las retenciones", "") == ("regulacion", "retenciones", "titulo", [])
    valor, palabras, lugar, otros = explicar("Nvidia Stock Tumbles as Analysts Cut Targets")
    assert (valor, palabras, lugar) == ("opinion", "analysts", "titulo") and [v for v, _ in otros] == ["mercado"]
    assert explicar("Novedades", "Presentó su balance") [2] == "resumen" and explicar("Hola") == ("sin_clasificar", None, None, [])


def test_la_pantalla_nombra_los_mismos_temas():
    pantalla = (Path(__file__).parents[1] / "frontend/src/main.tsx").read_text(encoding="utf-8")
    assert all(f'{valor}:"{nombre}"' in pantalla for valor, nombre in NOMBRES.items())
