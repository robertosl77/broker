"""Decisión 239: la espera general es del nivel 4 y la propia de cada autor, del nivel 3. Rige la más larga. Datos ficticios."""

import copy
import json
from pathlib import Path

import pytest

from backend import strategies
from backend.nivel3 import espera
from backend.nivel4.horario import CLAVE_ESPERA, se_puede_operar

COMPRA = {"evaluable": True, "accion": "COMPRAR", "modalidad": "INMEDIATA", "precio": 1000, "cantidad": 1, "lote": None, "motivo": "x"}
DIA = "2026-12-21"


def autor(minutos=None):
    e = copy.deepcopy(strategies.load("murphy"))
    if minutos is not None:
        e.setdefault("configuracion", {}).setdefault("parametros", {})["espera_compra_min"] = minutos
    return e


@pytest.mark.parametrize(("general", "propia", "primera"), [
    (10, None, "10:40"), (10, 60, "11:30"), (30, 5, "11:00"), (0, None, "10:30"), (0, 0, "10:30")])
def test_rige_la_mas_larga(general, propia, primera):
    horas = [f"{m // 60:02d}:{m % 60:02d}" for m in range(630, 720, 5)]
    compra = [h for h in horas if se_puede_operar(f"{DIA} {h}", {CLAVE_ESPERA: general})
              and espera.exigir(COMPRA, autor(propia), f"{DIA}T{h}:00-03:00")["accion"] == "COMPRAR"]
    assert compra[0] == primera


def test_el_motivo_dice_desde_que_hora_compra():
    r = espera.exigir(COMPRA, autor(60), f"{DIA}T11:20:00-03:00")
    assert (r["accion"], r["cantidad"], r["motivo"]) == ("ESPERAR", 0, "La estrategia no compra hasta las 11:30.")


def test_ninguna_estrategia_la_activa_todavia():
    for p in (Path(__file__).resolve().parents[1] / "docs/estrategias").glob("*.json"):
        assert "espera_compra_min" not in json.dumps(json.loads(p.read_text(encoding="utf-8"))), p.name
