"""Ventas obligadas de la estrategia (decisión 127): stop, cambio de tendencia y fin de la rueda.

Solo existen si la estrategia las declara en `configuracion.parametros` (`salida_en_stop`, `cerrar_en_el_dia`); hoy, Aziz y
Elder. Las demás siguen la decisión 108: los lotes esperan. Las decide Python antes de consultar a cualquier motor, así valen igual con
el mecánico y con una IA, y no dependen de que haya proyección. Acá solo está lo que manda el libro; si el límite de dinero deja
vender lo resuelve el nivel 4 (decisión 230)."""

from datetime import datetime

from .. import tecnica, velas
from ..nivel1.ejecutor import ejecutar
from ..nivel1.ejecutor import parametros as parametros_tecnica
from ..nivel2.aziz import JUGADAS, NIVEL_1, zona
from ..simulation_inputs import CIERRE_DEL_DIA
from . import stop_elder, stop_murphy
from .proponente import pesos

ULTIMAS_BARRAS = 4  # desde el corte de las 17:40: quedan cuatro barras para que la venta se ejecute completa

# decisión 133: la línea que sostiene la compra se mueve, y el stop con ella (A:7). En E1 y E7 el nivel es un precio fijo.
SIGUE = {"E5": "medias_intradia", "E6": "vwap", "E8": "vwap", "E9": "vwap"}


def parametros(estrategia):
    return ((estrategia or {}).get("configuracion") or {}).get("parametros") or {}


def fin_de_rueda(corte, margen=ULTIMAS_BARRAS):
    fin, t = CIERRE_DEL_DIA.get(), datetime.fromisoformat(corte)
    return fin - t.hour * 60 - t.minute <= margen * 5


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
    stop = stop_elder.alcanzado(lote, datos, corte, barras_del_recorrido(estrategia, config), ultimo, velas.del_autor(estrategia))
    if stop is not None:
        gana = lote.get("entrada") and stop >= lote["entrada"]
        return f"El precio tocó el stop {pesos(stop)}: se vende para {'cuidar lo ganado' if gana else 'cortar la pérdida'}.", "STOP"
    if (_tecnica(estrategia, "marea", "60min", corte, datos, config) or {}).get("marea") == "BAJA":
        return "El gráfico de una hora se dio vuelta y baja: Elder vende y sale.", "TENDENCIA"
    return None


def _es_murphy(estrategia):
    return ((estrategia or {}).get("nivel_3") or {}).get("modulo_mecanico") == "murphy_plazo"


def stop_de_murphy(estrategia, lote, corte, datos, config):
    """El stop de ahora, con los mínimos confirmados desde la compra (decisión 285)."""
    minimos = (_tecnica(estrategia, "retroceso", "1D", corte, datos, config) or {}).get("minimos")
    return stop_murphy.vigente(lote, minimos, parametros(estrategia)["stop_margen_pct"])


def _de_murphy(estrategia, lote, ultimo, corte, datos, config):
    """(motivo, código) si el precio tocó el stop o si la tendencia semanal dejó de subir."""
    semanal = _tecnica(estrategia, "tendencia_semanal", "1D", corte, datos, config)
    if semanal and semanal["tendencia"] != "ALCISTA":
        return "La tendencia semanal dejó de subir: se vende todo.", "TENDENCIA_SEMANAL"
    stop = stop_de_murphy(estrategia, lote, corte, datos, config)
    if stop_murphy.tocado(lote, stop, datos, corte, ultimo):
        gana = lote.get("entrada") and stop >= lote["entrada"]
        return f"El precio tocó el stop {pesos(stop)}: se vende para {'cuidar lo ganado' if gana else 'cortar la pérdida'}.", "STOP"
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


def _cierre_de_barra(lote, ultimo, datos):
    """El precio contra el que se mira un stop que se decide al cierre de una barra de 5 minutos (Aziz). Entre dos barras es el cierre de
    la última, si terminó después de comprar; el precio suelto de un minuto no alcanza (decisión 261)."""
    barras = ((datos or {}).get("intradiaria") or {}).get("barras") or []
    if not barras or datos["ultimo"]["hora"] <= barras[-1]["t"]:
        return ultimo
    return barras[-1]["c"] if barras[-1]["t"][:16] >= (lote.get("abierto") or "").replace(" ", "T") else None


def _tecnica_de(codigo, estrategia, lote):
    if codigo == "TENDENCIA":
        return tecnica.es("Marea de 60 minutos", "marea 60min")
    if codigo == "FIN_DE_RUEDA":
        return tecnica.regla("Fin de la rueda")
    if codigo == "TENDENCIA_SEMANAL":
        return tecnica.es("Tendencia semanal", "tendencia_semanal 1D")
    if _es_murphy(estrategia):
        return tecnica.es("Stop debajo del último mínimo", "retroceso 1D")
    jugada = JUGADAS.get(lote.get("jugada"))
    if _es_elder(estrategia):
        return tecnica.es("Stop de la barra de 10 minutos", "barra_previa 10min")
    return tecnica.es(f"Stop de la jugada {jugada}", *NIVEL_1[lote["jugada"]]) if jugada else tecnica.es("Stop")


def pedidas(estrategia, lotes, ultimo, corte, datos=None, config=None):
    """Las ventas que el autor manda hacer ahora, una por lote y en orden. No mira cuánto se gana o se pierde: eso es del nivel 4."""
    p = parametros(estrategia)
    for lote in lotes or [] if ultimo is not None else []:
        propia = _de_elder if _es_elder(estrategia) else _de_murphy if _es_murphy(estrategia) else None  # las que calculan su stop en cada corte
        del_autor = propia(estrategia, lote, ultimo, corte, datos, config) if propia and lote.get("stop") is not None else None
        stop = None if propia else stop_vigente(lote, linea(estrategia, lote, corte, datos, config), config)
        if del_autor:
            motivo, codigo = del_autor
        elif p.get("salida_en_stop") and stop is not None and (cierre := _cierre_de_barra(lote, ultimo, datos)) is not None and cierre < stop:
            motivo, codigo = f"El precio {pesos(cierre)} cayó por debajo del stop {pesos(stop)}: se vende para cortar la pérdida.", "STOP"
        elif p.get("cerrar_en_el_dia") and fin_de_rueda(corte):
            motivo, codigo = "Termina la rueda: se vende todo, no se dejan acciones para el día siguiente.", "FIN_DE_RUEDA"
        else:
            continue
        yield {"evaluable": True, "accion": "VENDER", "modalidad": "INMEDIATA", "precio": ultimo, "cantidad": lote["cantidad"],
               "lote": lote["id"], "motivo": motivo, "fundamentos": [], "salida_obligada": codigo,
               "tecnica": _tecnica_de(codigo, estrategia, lote)}
