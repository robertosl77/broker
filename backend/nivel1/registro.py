"""Catálogo de técnicas del nivel 1. Las estrategias referencian estos módulos; no ejecutan código ajeno."""

from .tecnicas import (
    accion_en_juego,
    barra_previa,
    caida_dia,
    canal,
    cierre_anterior,
    confirmacion_volumen,
    estocastico,
    macd,
    marea,
    media_salida,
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
    caida_dia, media_salida,  # Connors (decisión 130)
    marea, estocastico, barra_previa, canal,  # Elder (decisión 191)
)}


def registrada(modulo_ref):
    return modulo_ref in TECNICAS
