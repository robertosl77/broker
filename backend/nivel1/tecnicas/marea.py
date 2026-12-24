"""Primera pantalla de Elder: la «marea», la dirección del gráfico de una hora (E:43, págs. 237 y 238).

Es la pendiente de la media exponencial entre las dos últimas barras. Elder usa el histograma del MACD o, más simple, una media
exponencial de 13 barras: se tomó la segunda porque el histograma necesita unas 35 horas de historia. Parámetro: `media` (barras)."""

from ._velas import cerradas, numero
from .medias_intradia import exponencial

NOMBRE, VERSION, MARCOS = "marea", "1", ("60min",)


def calcular(parametros, datos, corte, marco):
    periodo = int(numero(parametros, "media"))
    barras, cob = cerradas(datos, marco, periodo + 1)
    media = exponencial([b[0] for b in barras], periodo)
    antes, ahora = media[-2], media[-1]
    return {"media": round(ahora), "media_anterior": round(antes), "periodo": periodo,
            "marea": "SUBE" if ahora > antes else "BAJA" if ahora < antes else "PLANA"}, cob
