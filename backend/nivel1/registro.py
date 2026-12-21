"""Catálogo de técnicas del nivel 1. Las estrategias referencian estos módulos; no ejecutan código ajeno."""

from .tecnicas import confirmacion_volumen, macd, medias_moviles, rsi, soporte_resistencia, tendencia

TECNICAS = {m.NOMBRE: m for m in (medias_moviles, rsi, macd, confirmacion_volumen, tendencia, soporte_resistencia)}


def registrada(modulo_ref):
    return modulo_ref in TECNICAS
