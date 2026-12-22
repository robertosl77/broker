"""Catálogo de técnicas del nivel 1. Las estrategias referencian estos módulos; no ejecutan código ajeno."""

from .tecnicas import (
    accion_en_juego,
    cierre_anterior,
    confirmacion_volumen,
    macd,
    medias_intradia,
    medias_moviles,
    patron_abcd,
    patrones_precio,
    rango_apertura,
    rsi,
    soporte_resistencia,
    tendencia,
    vwap,
)

TECNICAS = {m.NOMBRE: m for m in (
    medias_moviles, rsi, macd, confirmacion_volumen, tendencia, soporte_resistencia, patrones_precio,
    vwap, medias_intradia, cierre_anterior, accion_en_juego, rango_apertura, patron_abcd,  # Aziz (decisión 127)
)}


def registrada(modulo_ref):
    return modulo_ref in TECNICAS
