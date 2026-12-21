"""Catálogo de técnicas del nivel 1. Las estrategias referencian estos módulos; no ejecutan código ajeno."""

from .tecnicas import medias_moviles

TECNICAS = {medias_moviles.NOMBRE: medias_moviles}


def registrada(modulo_ref):
    return modulo_ref in TECNICAS
