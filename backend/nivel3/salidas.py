"""Ventas obligadas de la estrategia (decisión 127): stop y fin de la rueda.

Solo existen si la estrategia las declara en `configuracion.parametros` (`salida_en_stop`, `cerrar_en_el_dia`); hoy, Aziz. Las
demás siguen la decisión 108: los lotes esperan. Las decide Python antes de consultar a cualquier motor, así valen igual con
el mecánico y con una IA, y no dependen de que haya proyección. No las frena la ganancia mínima: su fin es cortar la pérdida."""

from ..nivel2.python import barras_restantes
from .proponente import pesos

ULTIMAS_BARRAS = 4  # desde el corte de las 16:10: quedan cuatro barras para que la venta se ejecute completa


def parametros(estrategia):
    return ((estrategia or {}).get("configuracion") or {}).get("parametros") or {}


def fin_de_rueda(corte, margen=ULTIMAS_BARRAS):
    return barras_restantes(corte)[0] <= margen


def stop_vigente(lote):
    """El stop con el que se compró; vendida una parte, sube al precio de entrada (A:7)."""
    if lote.get("stop") is None:
        return None
    if lote.get("restante") and lote.get("comprada") and lote["restante"] < lote["comprada"] and lote.get("entrada"):
        return max(lote["stop"], lote["entrada"])
    return lote["stop"]


def obligada(estrategia, lotes, ultimo, corte):
    """La venta que no se discute, o None. Con varios lotes en esa situación, uno por corte: el primero."""
    p = parametros(estrategia)
    if ultimo is None:
        return None
    for lote in lotes or []:
        stop = stop_vigente(lote)
        if p.get("salida_en_stop") and stop is not None and ultimo < stop:
            motivo = f"El precio {pesos(ultimo)} cayó por debajo del stop {pesos(stop)}: se vende para cortar la pérdida."
            codigo = "STOP"
        elif p.get("cerrar_en_el_dia") and fin_de_rueda(corte):
            motivo = "Termina la rueda: se vende todo, no se dejan acciones para el día siguiente."
            codigo = "FIN_DE_RUEDA"
        else:
            continue
        return {"evaluable": True, "accion": "VENDER", "modalidad": "INMEDIATA", "precio": ultimo, "cantidad": lote["cantidad"],
                "lote": lote["id"], "motivo": motivo, "fundamentos": [], "salida_obligada": codigo}
    return None
