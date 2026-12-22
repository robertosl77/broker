"""Media corta de salida (Connors, C:XIII): si la acción está cerrando por encima de su promedio de pocos días.

El precio de ahora cuenta como cierre de hoy, así cerca del final de la rueda dice lo mismo que diría el cierre. Parámetro: dias.
`nivel` es el precio desde el que hoy queda por encima: el promedio de los cierres anteriores que entran en la cuenta.
"""

from statistics import mean

from ..contrato import Omitida, cobertura, serie

NOMBRE, VERSION, MARCOS = "media_salida", "1", ("1D",)


def calcular(parametros, datos, corte, marco):
    dias = (parametros or {}).get("dias")
    if not isinstance(dias, int) or isinstance(dias, bool) or dias < 2:
        raise Omitida("Falta el parámetro 'dias' o es menor que 2.", codigo="PARAMETRO_AUSENTE")
    barras = serie(datos, marco, corte)
    cob = cobertura(marco, dias - 1, barras)
    if len(barras) < dias - 1:
        raise Omitida(f"Hacen falta {dias - 1} cierres diarios y hay {len(barras)}.", cob, "COBERTURA_INSUFICIENTE")
    precio = ((datos or {}).get("ultimo") or {}).get("precio")
    if precio is None:
        raise Omitida("No hay último valor de la acción.", cob, "ULTIMO_AUSENTE")
    previos = [b["c"] for b in barras[-(dias - 1):]]
    nivel = mean(previos)
    return {"ultimo": precio, "dias": dias, "valor": round(mean([*previos, precio])), "nivel": round(nivel),
            "posicion": "ARRIBA" if precio > nivel else "ABAJO" if precio < nivel else "IGUAL"}, cob
