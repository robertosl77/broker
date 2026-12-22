"""Ventas obligadas de la estrategia (decisión 127): stop y fin de la rueda.

Solo existen si la estrategia las declara en `configuracion.parametros` (`salida_en_stop`, `cerrar_en_el_dia`); hoy, Aziz. Las
demás siguen la decisión 108: los lotes esperan. Las decide Python antes de consultar a cualquier motor, así valen igual con
el mecánico y con una IA, y no dependen de que haya proyección. No las frena la ganancia mínima: su fin es cortar la pérdida."""

from ..nivel1.ejecutor import ejecutar
from ..nivel1.ejecutor import parametros as parametros_tecnica
from ..nivel2.aziz import zona
from ..nivel2.python import barras_restantes
from .proponente import pesos

ULTIMAS_BARRAS = 4  # desde el corte de las 16:10: quedan cuatro barras para que la venta se ejecute completa

# decisión 133: la línea que sostiene la compra se mueve, y el stop con ella (A:7). En E1 y E7 el nivel es un precio fijo.
SIGUE = {"E5": "medias_intradia", "E6": "vwap", "E8": "vwap", "E9": "vwap"}


def parametros(estrategia):
    return ((estrategia or {}).get("configuracion") or {}).get("parametros") or {}


def fin_de_rueda(corte, margen=ULTIMAS_BARRAS):
    return barras_restantes(corte)[0] <= margen


def linea(estrategia, lote, corte, datos, config):
    """Valor actual del VWAP o de la media que sostiene la compra; None si su stop es fijo o no se puede calcular."""
    ident = SIGUE.get(lote.get("jugada"))
    tecnica = next((t for t in ((estrategia or {}).get("nivel_1") or {}).get("tecnicas") or [] if t["id"] == ident), None)
    if not tecnica or not datos:
        return None
    r = ejecutar({"tecnica": tecnica["modulo_ref"], "parametros": parametros_tecnica(estrategia, tecnica, config),
                  "corte": corte, "datos": datos}, "5min")["resultado"]
    if not r:
        return None
    return r["medias"][0]["valor"] if ident == "medias_intradia" else r["valor"]


def stop_vigente(lote, sosten=None, config=None):
    """Debajo de la línea que sostiene la compra o, si no se mueve, el stop con el que se compró. Vendida una parte, sube al
    precio de entrada (A:7)."""
    if lote.get("stop") is None:
        return None
    if sosten is not None:
        lote = {**lote, "stop": round(sosten * (1 - zona(config)))}
    if lote.get("restante") and lote.get("comprada") and lote["restante"] < lote["comprada"] and lote.get("entrada"):
        return max(lote["stop"], lote["entrada"])
    return lote["stop"]


def obligada(estrategia, lotes, ultimo, corte, datos=None, config=None):
    """La venta que no se discute, o None. Con varios lotes en esa situación, uno por corte: el primero."""
    p = parametros(estrategia)
    if ultimo is None:
        return None
    for lote in lotes or []:
        stop = stop_vigente(lote, linea(estrategia, lote, corte, datos, config), config)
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
