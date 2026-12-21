"""Catálogo de técnicas del nivel 1. Las estrategias referencian estos módulos; no ejecutan código ajeno."""

from .tecnicas import macd, medias_moviles, rsi

TECNICAS = {m.NOMBRE: m for m in (medias_moviles, rsi, macd)}


def registrada(modulo_ref):
    return modulo_ref in TECNICAS
