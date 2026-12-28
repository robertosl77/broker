"""Canal de Elder en el gráfico de 10 minutos (E:45, págs. 247 a 253): dos líneas a la misma distancia de una media exponencial.

El ancho se ajusta para que adentro quede casi todo el precio reciente (`contiene_pct`; Elder pide entre 90 y 95). Debajo de la línea de
abajo la acción está barata y en la de arriba, cara: ahí se toma ganancia. Parámetros: `media` y `barras`, las que se miran."""

from math import ceil

from ._velas import cerradas, numero
from .medias_intradia import exponencial

NOMBRE, VERSION, MARCOS = "canal", "1", ("10min",)


def calcular(parametros, datos, corte, marco):
    periodo, cantidad, contiene = int(numero(parametros, "media")), int(numero(parametros, "barras")), numero(parametros, "contiene_pct")
    barras, cob = cerradas(datos, marco, periodo + cantidad - 1, corte)
    media = exponencial([b[0] for b in barras], periodo)
    # lo que se aleja de la media cada mínimo y cada máximo, como fracción: el ancho deja adentro el porcentaje pedido
    lejos = sorted(abs(x / m - 1) for b, m in zip(barras[-cantidad:], media[-cantidad:]) for x in b[1:])
    ancho = lejos[min(len(lejos), ceil(len(lejos) * contiene / 100)) - 1]
    return {"media": round(media[-1]), "abajo": round(media[-1] * (1 - ancho)), "arriba": round(media[-1] * (1 + ancho)),
            "ancho_pct": round(ancho * 100, 2)}, cob
