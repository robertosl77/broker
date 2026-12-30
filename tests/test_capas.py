"""Decisión 230: cada nivel tiene un solo tema. El autor no conoce los límites de dinero y el dinero no conoce los libros."""

import re
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1] / "backend"


def fuente(carpeta):
    return {p.name: p.read_text(encoding="utf-8") for p in (RAIZ / carpeta).glob("*.py")}


def test_ningun_nivel_usa_uno_de_arriba():
    for nivel in (1, 2, 3):
        arriba = "|".join(f"nivel{n}" for n in range(nivel + 1, 5)) + "|cycle"
        for nombre, texto in fuente(f"nivel{nivel}").items():
            assert not re.search(rf"^\s*(from|import) .*\b({arriba})\b", texto, re.MULTILINE), f"nivel{nivel}/{nombre}"


def test_el_autor_no_mira_el_limite_de_perdida():
    for nombre, texto in fuente("nivel3").items():
        assert "delta_perdida_diaria" not in texto and "permitir_perdida" not in texto, nombre


def test_el_dinero_no_nombra_a_ningun_autor():
    for nombre, texto in fuente("nivel4").items():
        assert not re.search(r"elder|aziz|murphy|connors|roberto", texto, re.IGNORECASE), nombre
