"""Estrategias disponibles. Hoy una sola (Murphy), leída de docs/estrategias.

Pendiente (#51): vigencias con cierre y apertura elegibles desde la aplicación (I-039)."""

import json
from pathlib import Path

CARPETA = Path(__file__).resolve().parents[1] / "docs" / "estrategias"


def load(autor="murphy"):
    return json.loads((CARPETA / f"{autor}.json").read_text(encoding="utf-8"))


def active(c=None, account_id=None):
    return load("murphy")


def label(strategy):
    ident = strategy.get("identificacion") or {}
    return ident.get("id") or ident.get("nombre"), ident.get("version")
