"""Cierre del día anterior (Aziz, A:7, estrategia 8 «de rojo a verde»): un soporte o resistencia fuerte.

Por debajo de ese cierre la acción está «en rojo» (baja en el día); por encima, «en verde». Sin parámetros.
"""

from ..contrato import Omitida, cobertura, serie

NOMBRE, VERSION, MARCOS = "cierre_anterior", "1", ("1D",)


def calcular(parametros, datos, corte, marco):
    barras = serie(datos, marco, corte)
    cob = cobertura(marco, 1, barras)
    if not barras:
        raise Omitida("No hay cierre del día anterior.", cob, "COBERTURA_INSUFICIENTE")
    precio = ((datos or {}).get("ultimo") or {}).get("precio")
    if precio is None:
        raise Omitida("No hay último valor de la acción.", cob, "ULTIMO_AUSENTE")
    valor = barras[-1]["c"]
    return {
        "ultimo": precio,
        "valor": valor,
        "variacion_pct": round(100 * (precio / valor - 1), 2),
        "color": "VERDE" if precio > valor else "ROJO" if precio < valor else "IGUAL",
        "dia": barras[-1]["t"][:10],
    }, cob
