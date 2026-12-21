"""Catálogo de técnicas del nivel 1. Las estrategias referencian estos módulos; no ejecutan código ajeno."""

from .tecnicas import medias_moviles, rsi

TECNICAS = {m.NOMBRE: m for m in (medias_moviles, rsi)}


def registrada(modulo_ref):
    return modulo_ref in TECNICAS
