"""Rango de apertura y su ruptura, «Opening Range Breakout» (Aziz, A:7, estrategia 9).

El rango es el máximo y el mínimo de los primeros `minutos` de la rueda. Vale si es menor que lo que la acción se mueve en
un día común (ATR, promedio de `atr_dias`). Ruptura RECIENTE: el precio está arriba del máximo (o debajo del mínimo) y en las
dos barras anteriores todavía estaba adentro; Aziz entra en ese momento, no más tarde. Con barras sin máximo ni mínimo
usa los cierres, y el rango diario es la diferencia con el cierre anterior.
Parámetros (sin valores por defecto): `minutos`, `atr_dias`.
"""

from ..contrato import Omitida, cobertura, instante, serie
from .vwap import del_dia

NOMBRE, VERSION, MARCOS = "rango_apertura", "1", ("5min",)
APERTURA = "10:30"


def rango_diario(barras, dias):
    """ATR: promedio del rango verdadero de los últimos `dias` días."""
    rangos = []
    for previo, b in zip(barras[-dias - 1:-1], barras[-dias:], strict=True):
        alto, bajo = b.get("h") or b["c"], b.get("l") or b["c"]
        rangos.append(max(alto - bajo, abs(alto - previo["c"]), abs(bajo - previo["c"])))
    return sum(rangos) / dias


def calcular(parametros, datos, corte, marco):
    minutos, dias = ((parametros or {}).get(k) for k in ("minutos", "atr_dias"))
    if any(not isinstance(x, int) or isinstance(x, bool) or x < 1 for x in (minutos, dias)):
        raise Omitida("Faltan 'minutos' o 'atr_dias' (enteros positivos).", codigo="PARAMETRO_AUSENTE")
    barras, diarias = del_dia(serie(datos, marco, corte), corte), serie(datos, "1D", corte)
    apertura = instante(corte).replace(hour=int(APERTURA[:2]), minute=int(APERTURA[3:]), second=0, microsecond=0)
    def pasados(b):
        return (instante(b["t"]) - apertura).total_seconds() / 60
    iniciales, resto = [b for b in barras if pasados(b) <= minutos], [b for b in barras if pasados(b) > minutos]
    cob = cobertura(marco, minutos // 5 + 2, barras)
    if not iniciales or not resto:
        raise Omitida(f"Todavía no terminaron los primeros {minutos} minutos de la rueda.", cob, "COBERTURA_INSUFICIENTE")
    if len(iniciales) < minutos // 5 + 1:  # sin precios de la apertura no hay rango: uno parcial inventaría rupturas (decisión 142)
        raise Omitida(f"Faltan precios de los primeros {minutos} minutos de la rueda.", cob, "COBERTURA_INSUFICIENTE")
    if len(diarias) <= dias:
        raise Omitida(f"Hacen falta {dias + 1} días para el rango diario y hay {len(diarias)}.", cob, "COBERTURA_INSUFICIENTE")
    maximo, minimo = max(b.get("h") or b["c"] for b in iniciales), min(b.get("l") or b["c"] for b in iniciales)
    atr = rango_diario(diarias, dias)
    ultima, anteriores = barras[-1]["c"], [b["c"] for b in barras[-3:-1]]
    if ultima > maximo:
        ruptura, reciente = "ARRIBA", any(c <= maximo for c in anteriores)
    elif ultima < minimo:
        ruptura, reciente = "ABAJO", any(c >= minimo for c in anteriores)
    else:
        ruptura, reciente = "NINGUNA", False
    return {
        "minutos": minutos,
        "maximo": {"valor": maximo},
        "minimo": {"valor": minimo},
        "atr": {"valor": round(atr)},
        "rango_valido": maximo - minimo < atr,
        "ruptura": ruptura,
        "reciente": reciente,
        "hasta": barras[-1]["t"],
    }, cob
