"""Ventas obligadas de la estrategia (decisión 127): stop y fin de la rueda.

Solo existen si la estrategia las declara en `configuracion.parametros` (`salida_en_stop`, `cerrar_en_el_dia`); hoy, Aziz y
Elder. Las demás siguen la decisión 108: los lotes esperan. Las decide Python antes de consultar a cualquier motor, así valen igual con
el mecánico y con una IA, y no dependen de que haya proyección. No las frena la ganancia mínima: su fin es cortar la pérdida.
El delta de pérdida diaria se aplica en el control común del nivel 3, sin alterar la señal del autor. Las
configuraciones anteriores sin el nuevo parámetro conservan su comportamiento legado."""

from ..nivel1.ejecutor import ejecutar
from ..nivel1.ejecutor import parametros as parametros_tecnica
from ..nivel2.aziz import zona
from ..nivel2.python import barras_restantes
from . import controles, stop_elder
from .proponente import pesos

ULTIMAS_BARRAS = 4  # desde el corte de las 17:40: quedan cuatro barras para que la venta se ejecute completa

# decisión 133: la línea que sostiene la compra se mueve, y el stop con ella (A:7). En E1 y E7 el nivel es un precio fijo.
SIGUE = {"E5": "medias_intradia", "E6": "vwap", "E8": "vwap", "E9": "vwap"}


def parametros(estrategia):
    return ((estrategia or {}).get("configuracion") or {}).get("parametros") or {}


def fin_de_rueda(corte, margen=ULTIMAS_BARRAS):
    return barras_restantes(corte)[0] <= margen


def _es_elder(estrategia):
    return ((estrategia or {}).get("nivel_3") or {}).get("modulo_mecanico") == "elder"


def _tecnica(estrategia, ident, marco, corte, datos, config):
    """El resultado de una técnica de la estrategia, o None."""
    tecnica = next((t for t in ((estrategia or {}).get("nivel_1") or {}).get("tecnicas") or [] if t["id"] == ident), None)
    if not tecnica or not datos:
        return None
    return ejecutar({"tecnica": tecnica["modulo_ref"], "parametros": parametros_tecnica(estrategia, tecnica, config),
                     "corte": corte, "datos": datos}, marco)["resultado"]


def barras_del_recorrido(estrategia, config):
    """Cuántas barras de 10 minutos se promedian para saber cuánto mide una (Elder)."""
    tecnica = next(t for t in estrategia["nivel_1"]["tecnicas"] if t["id"] == "barra_previa")
    return int(parametros_tecnica(estrategia, tecnica, config)["barras"])


def _de_elder(estrategia, lote, ultimo, corte, datos, config):
    """(motivo, código) si el precio tocó el stop o si la hora se dio vuelta (E:43)."""
    stop = stop_elder.alcanzado(lote, datos, corte, barras_del_recorrido(estrategia, config), ultimo)
    if stop is not None:
        gana = lote.get("entrada") and stop >= lote["entrada"]
        return f"El precio tocó el stop {pesos(stop)}: se vende para {'cuidar lo ganado' if gana else 'cortar la pérdida'}.", "STOP"
    if (_tecnica(estrategia, "marea", "60min", corte, datos, config) or {}).get("marea") == "BAJA":
        return "El gráfico de una hora se dio vuelta y baja: Elder vende y sale.", "TENDENCIA"
    return None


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


def _que_salen(estrategia, lotes, ultimo, corte, datos, config):
    """(lote, motivo, código) de cada lote que la estrategia manda vender ahora."""
    p = parametros(estrategia)
    for lote in lotes or [] if ultimo is not None else []:
        de_elder = _de_elder(estrategia, lote, ultimo, corte, datos, config) if _es_elder(estrategia) and lote.get("stop") is not None else None
        stop = None if _es_elder(estrategia) else stop_vigente(lote, linea(estrategia, lote, corte, datos, config), config)
        if de_elder:
            yield lote, *de_elder
        elif p.get("salida_en_stop") and stop is not None and ultimo < stop:
            yield lote, f"El precio {pesos(ultimo)} cayó por debajo del stop {pesos(stop)}: se vende para cortar la pérdida.", "STOP"
        elif p.get("cerrar_en_el_dia") and fin_de_rueda(corte):
            yield lote, "Termina la rueda: se vende todo, no se dejan acciones para el día siguiente.", "FIN_DE_RUEDA"


def _minimo(estrategia, lote, corte, config):
    """El menor precio al que se puede vender el lote, o None si el usuario permite vender en pérdida (decisión 199)."""
    if controles.permite_perdida(config):
        return None
    return controles.precio_minimo(lote, config, corte[:10], parametros(estrategia).get("delta_minimo_neto_por_unidad"))


def obligada(estrategia, lotes, ultimo, corte, datos=None, config=None):
    """La venta que no se discute, o None. Con varios lotes en esa situación, uno por corte: el primero."""
    for lote, motivo, codigo in _que_salen(estrategia, lotes, ultimo, corte, datos, config):
        minimo = _minimo(estrategia, lote, corte, config)
        if minimo is None or ultimo >= minimo:
            return {"evaluable": True, "accion": "VENDER", "modalidad": "INMEDIATA", "precio": ultimo, "cantidad": lote["cantidad"],
                    "lote": lote["id"], "motivo": motivo, "fundamentos": [], "salida_obligada": codigo}
    return None


def retenida(estrategia, lotes, ultimo, corte, datos=None, config=None):
    """Por qué se conserva un lote que la estrategia vendería perdiendo, o None."""
    if controles.permite_perdida(config):
        return None
    for lote, _, codigo in _que_salen(estrategia, lotes, ultimo, corte, datos, config):
        minimo = _minimo(estrategia, lote, corte, config)
        if ultimo < minimo:
            causa = {"STOP": "el precio tocó su stop", "TENDENCIA": "la hora se dio vuelta"}.get(codigo, "termina la rueda")
            return f"La estrategia vendería porque {causa}, pero elegiste no vender en pérdida: se espera a {pesos(minimo)}."
    return None
