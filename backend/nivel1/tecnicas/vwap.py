"""VWAP: precio medio del día ponderado por volumen (Aziz, A:7, estrategia 6; su indicador principal).

Suma de precio x volumen dividida por el volumen, desde la apertura hasta el corte. Con el precio arriba mandan los
compradores; abajo, los vendedores. Si la barra trae máximo y mínimo (`h`, `l`) usa el precio típico (h + l + c) / 3; si
solo trae el cierre, el cierre. No tiene parámetros: Aziz lo usa sin tocar nada.
"""

from ..contrato import Omitida, cobertura, instante, serie

NOMBRE, VERSION, MARCOS = "vwap", "1", ("5min",)


def del_dia(barras, corte):
    """Solo las barras de la rueda del corte: el VWAP vuelve a empezar en cada apertura."""
    dia = instante(corte).date().isoformat()
    return [b for b in barras if b["t"][:10] == dia]


def tipico(b):
    return (b["h"] + b["l"] + b["c"]) / 3 if b.get("h") and b.get("l") else b["c"]


def calcular(parametros, datos, corte, marco):
    barras = del_dia(serie(datos, marco, corte), corte)
    cob = cobertura(marco, 1, barras)
    if not barras:
        raise Omitida("Todavía no hay barras de la rueda.", cob, "COBERTURA_INSUFICIENTE")
    if any(b.get("v") is None for b in barras):
        raise Omitida("Faltan datos de volumen de la rueda.", cob, "DATOS_AUSENTES")
    volumen = sum(b["v"] for b in barras)
    if volumen <= 0:
        raise Omitida("Todavía no hubo volumen en la rueda.", cob, "SIN_VOLUMEN")
    precio = ((datos or {}).get("ultimo") or {}).get("precio")
    if precio is None:
        raise Omitida("No hay último valor de la acción.", cob, "ULTIMO_AUSENTE")
    valor = round(sum(tipico(b) * b["v"] for b in barras) / volumen)
    return {
        "ultimo": precio,
        "valor": valor,
        "posicion": "ARRIBA" if precio > valor else "ABAJO" if precio < valor else "IGUAL",
        "distancia_pct": round(100 * (precio / valor - 1), 2),
        "volumen": volumen,
        "hasta": barras[-1]["t"],
    }, cob
