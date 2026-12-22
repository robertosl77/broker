"""Acción en juego, «Stock in Play» (Aziz, A:4 y regla 7): la que ese día se mueve más que lo habitual.

Mira dos cosas: la brecha de apertura (cuánto abrió por encima o por debajo del cierre anterior; Aziz pide más de 2 %) y
el volumen relativo (lo operado hasta el corte contra lo que se opera en promedio a esa altura de la rueda; pide más que lo
habitual). La noticia que la mueve (el «catalizador») no la mide: sale del grafo de noticias.
Parámetros (sin valores por defecto): `brecha_pct`, `volumen_relativo` y `dias` del promedio.
"""

from ...simulation_inputs import APERTURA, BARRAS_POR_RUEDA
from ..contrato import Omitida, cobertura, instante, serie
from .vwap import del_dia

NOMBRE, VERSION, MARCOS = "accion_en_juego", "1", ("5min",)


def _positivo(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool) and x > 0


def calcular(parametros, datos, corte, marco):
    p = parametros or {}
    brecha_min, relativo_min, dias = p.get("brecha_pct"), p.get("volumen_relativo"), p.get("dias")
    if not _positivo(brecha_min) or not _positivo(relativo_min) or not isinstance(dias, int) or isinstance(dias, bool) or dias < 1:
        raise Omitida("Faltan 'brecha_pct', 'volumen_relativo' o 'dias'.", codigo="PARAMETRO_AUSENTE")
    hoy, previas = del_dia(serie(datos, marco, corte), corte), serie(datos, "1D", corte)
    cob = cobertura("1D", dias, previas)
    if not hoy or len(previas) < dias:
        raise Omitida(f"Hacen falta barras de hoy y {dias} días anteriores; hay {len(hoy)} y {len(previas)}.", cob,
                      "COBERTURA_INSUFICIENTE")
    if any(b.get("v") is None for b in hoy + previas[-dias:]):
        raise Omitida("Faltan datos de volumen.", cob, "DATOS_AUSENTES")
    # por la hora y no por las barras que hay: el volumen del día incluye el tramo sin datos (decisión 142)
    ultima = instante(hoy[-1]["t"])
    transcurridas = (ultima.hour * 60 + ultima.minute - APERTURA) // 5 + 1
    habitual = sum(b["v"] for b in previas[-dias:]) / dias * min(1, transcurridas / BARRAS_POR_RUEDA)
    if habitual <= 0:
        raise Omitida("No hubo volumen en el período de comparación.", cob, "SIN_VOLUMEN")
    brecha = 100 * (hoy[0]["c"] / previas[-1]["c"] - 1)
    # `va`: lo operado en todo el día según IOL, que incluye los tramos sin datos (decisión 144)
    operado = hoy[-1]["va"] if "va" in hoy[-1] else sum(b["v"] for b in hoy)
    relativo = operado / habitual
    return {
        "brecha_apertura_pct": round(brecha, 2),
        "volumen_relativo": round(relativo, 2),
        "operado": round(operado),
        "habitual": round(habitual),
        "brecha": abs(brecha) >= brecha_min,
        "volumen_alto": relativo > relativo_min,
        "en_juego": abs(brecha) >= brecha_min and relativo > relativo_min,
        "hasta": hoy[-1]["t"],
    }, cob
