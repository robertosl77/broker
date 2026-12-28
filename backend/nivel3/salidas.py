"""Ventas obligadas de la estrategia (decisión 127): stop y fin de la rueda.

Solo existen si la estrategia las declara en `configuracion.parametros` (`salida_en_stop`, `cerrar_en_el_dia`); hoy, Aziz y
Elder. Las demás siguen la decisión 108: los lotes esperan. Las decide Python antes de consultar a cualquier motor, así valen igual con
el mecánico y con una IA, y no dependen de que haya proyección. La ganancia mínima solo las frena con el límite de pérdida en 0 (decisión 229).
Por encima de la señal del autor está el límite de pérdida diaria por empresa (decisión 216): el lote que lo superaría se conserva."""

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


def _retiene(estrategia, lote, ultimo, corte, config, balance):
    """El resultado neto que dejaría esa venta si supera la pérdida diaria permitida en la empresa o, con el límite en 0, si no llega a
    la ganancia mínima (decisiones 216 y 229). None si se puede vender. Es el mismo cálculo del control común, que igual se vuelve a hacer al enviar y al ejecutar."""
    neto = controles.neto_venta(lote, lote["cantidad"], ultimo, config or {}, corte[:10])[0]
    if not controles.perdida_autorizada(balance, neto, config):
        return neto
    falta = controles.limite_perdida(config) == 0 and controles.CLAVE_PERDIDA in config and neto < _minimo(estrategia, config) * lote["cantidad"]
    return neto if falta else None


def _minimo(estrategia, config):
    return controles.minimo_por_accion(config, parametros(estrategia).get("delta_minimo_neto_por_unidad"))


def obligada(estrategia, lotes, ultimo, corte, datos=None, config=None, balance=None):
    """La venta que no se discute, o None. Con varios lotes en esa situación, uno por corte: el primero que se puede vender. Uno
    retenido por el límite de pérdida no tapa a los demás (decisión 227). `balance`: lo ganado o perdido hoy en la empresa."""
    for lote, motivo, codigo in _que_salen(estrategia, lotes, ultimo, corte, datos, config):
        if _retiene(estrategia, lote, ultimo, corte, config, balance) is None:
            return {"evaluable": True, "accion": "VENDER", "modalidad": "INMEDIATA", "precio": ultimo, "cantidad": lote["cantidad"],
                    "lote": lote["id"], "motivo": motivo, "fundamentos": [], "salida_obligada": codigo}
    return None


def retenida(estrategia, lotes, ultimo, corte, datos=None, config=None, balance=None):
    """Lo que la estrategia vendería y el límite de pérdida diaria no deja, o None: la señal del autor y el freno de Broker quedan
    escritos por separado."""
    for lote, _, codigo in _que_salen(estrategia, lotes, ultimo, corte, datos, config):
        neto = _retiene(estrategia, lote, ultimo, corte, config, balance)
        if neto is not None:
            causa = {"STOP": "el precio tocó su stop", "TENDENCIA": "la hora se dio vuelta"}.get(codigo, "termina la rueda")
            limite = controles.limite_perdida(config)
            if neto >= 0:  # decisión 229
                return {"lote": lote["id"], "salida": codigo, "neto": neto, "balance": balance, "limite": limite, "codigo": "DELTA_INSUFICIENTE",
                        "motivo": f"La estrategia vendería porque {causa}, pero quedarían {pesos(neto)} con las comisiones y tu ganancia "
                                  f"mínima pide {pesos(_minimo(estrategia, config) * lote['cantidad'])} por {lote['cantidad']} acciones. Se conserva."}
            if limite == 0:
                return {"lote": lote["id"], "salida": codigo, "neto": neto, "balance": balance, "limite": limite,
                        "motivo": f"La estrategia vendería porque {causa}, pero perdería {pesos(-neto)} con las comisiones y tu límite de "
                                  "pérdida diaria es $ 0: no se vende perdiendo. Se conserva."}
            hoy = "no se conoce el resultado de hoy en esta empresa" if balance is None else (
                f"hoy esta empresa lleva {'ganados' if balance >= 0 else 'perdidos'} {pesos(abs(balance))}")
            return {"lote": lote["id"], "salida": codigo, "neto": neto, "balance": balance, "limite": limite,
                    "motivo": f"La estrategia vendería porque {causa}, pero perdería {pesos(-neto)} y {hoy}: pasaría tu límite de "
                              f"pérdida diaria ({pesos(limite)}). Se conserva."}
    return None
