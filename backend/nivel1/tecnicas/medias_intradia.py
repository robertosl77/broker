"""Medias móviles del gráfico de 5 minutos (Aziz, A:5 y A:7, estrategia 5): exponenciales de 9 y 20 barras y
simples de 50 y 200.

Parámetros (sin valores por defecto): `exponenciales` y `simples`, listas de períodos en barras. Cada media se informa
recién cuando hay barras suficientes; las que no llegan quedan en `faltan`. La exponencial arranca en la media simple
de sus primeras barras, igual que el MACD.
"""

from statistics import mean

from ..contrato import Omitida, cobertura, serie

NOMBRE, VERSION, MARCOS = "medias_intradia", "1", ("5min",)


def exponencial(cierres, periodo):
    """Valores de la media desde que hay barras suficientes (vacío si no alcanzan)."""
    if len(cierres) < periodo:
        return []
    k, valores = 2 / (periodo + 1), [mean(cierres[:periodo])]
    for c in cierres[periodo:]:
        valores.append(c * k + valores[-1] * (1 - k))
    return valores


def _periodos(parametros, clave):
    lista = (parametros or {}).get(clave)
    if not isinstance(lista, list) or not lista or not all(isinstance(p, int) and not isinstance(p, bool) and p > 0 for p in lista):
        raise Omitida(f"Falta el parámetro '{clave}' o no es una lista de enteros positivos.", codigo="PARAMETRO_AUSENTE")
    return sorted(set(lista))


def calcular(parametros, datos, corte, marco):
    exponenciales, simples = _periodos(parametros, "exponenciales"), _periodos(parametros, "simples")
    barras = serie(datos, marco, corte)
    cob = cobertura(marco, exponenciales[0], barras)
    if len(barras) < exponenciales[0]:
        raise Omitida(f"Hacen falta {exponenciales[0]} barras de 5 minutos y hay {len(barras)}.", cob, "COBERTURA_INSUFICIENTE")
    precio = ((datos or {}).get("ultimo") or {}).get("precio")
    if precio is None:
        raise Omitida("No hay último valor de la acción.", cob, "ULTIMO_AUSENTE")
    cierres, medias, faltan = [b["c"] for b in barras], [], []
    for tipo, periodos in (("EXPONENCIAL", exponenciales), ("SIMPLE", simples)):
        for p in periodos:
            if len(cierres) < p:
                faltan.append({"tipo": tipo, "periodo": p})
                continue
            serie_media = exponencial(cierres, p) if tipo == "EXPONENCIAL" else [mean(cierres[-p - 1:-1]), mean(cierres[-p:])]
            medias.append({"tipo": tipo, "periodo": p, "valor": round(serie_media[-1]),
                           "sube": len(serie_media) > 1 and len(cierres) > p and serie_media[-1] > serie_media[-2]})
    # tendencia alrededor de la media rápida: el precio, la rápida y la siguiente en orden, y la rápida en movimiento
    rapidas = [m for m in medias if m["tipo"] == "EXPONENCIAL"][:2]
    tendencia = "SIN_TENDENCIA"
    if len(rapidas) == 2:
        rapida, lenta = rapidas
        if precio >= rapida["valor"] > lenta["valor"] and rapida["sube"]:
            tendencia = "ALCISTA"
        elif precio <= rapida["valor"] < lenta["valor"] and not rapida["sube"]:
            tendencia = "BAJISTA"
    return {"ultimo": precio, "medias": medias, "faltan": faltan, "tendencia": tendencia, "hasta": barras[-1]["t"]}, cob
