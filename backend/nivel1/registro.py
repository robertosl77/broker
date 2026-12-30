"""Catálogo de técnicas del nivel 1. Las estrategias referencian estos módulos; no ejecutan código ajeno."""

from .tecnicas import (
    accion_en_juego,
    barra_previa,
    caida_dia,
    canal,
    cierre_anterior,
    confirmacion_volumen,
    estocastico,
    elder_ray,
    indice_fuerza,
    williams_r,
    macd,
    marea,
    media_salida,
    medias_intradia,
    medias_moviles,
    patron_abcd,
    patrones_precio,
    rango_apertura,
    retroceso,
    rsi,
    ruptura_semanas,
    soporte_resistencia,
    tendencia,
    tendencia_semanal,
    vwap,
)

TECNICAS = {m.NOMBRE: m for m in (
    medias_moviles, rsi, macd, confirmacion_volumen, tendencia, soporte_resistencia, patrones_precio,
    vwap, medias_intradia, cierre_anterior, accion_en_juego, rango_apertura, patron_abcd,  # Aziz (decisión 127)
    caida_dia, media_salida,  # Connors (decisión 130)
    marea, estocastico, elder_ray, williams_r, indice_fuerza, barra_previa, canal,  # Elder (decisión 191)
    tendencia_semanal, retroceso, ruptura_semanas,  # Murphy en su plazo (decisión 285)
)}


def registrada(modulo_ref):
    return modulo_ref in TECNICAS
