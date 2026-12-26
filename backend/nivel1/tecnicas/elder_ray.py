"""Elder-Ray (E:41, pp. 221-227; E:43, pp. 239-240), en 10 minutos.
Bull Power = máximo - EMA13; Bear Power = mínimo - EMA13. La marea se decide en N2.
"""

from ._divergencias_elder import divergencias, nueva, _pivotes
from ._velas import cerradas, entero
from .medias_intradia import exponencial

NOMBRE, VERSION, MARCOS = "elder_ray", "1", ("10min",)


def calcular(parametros, datos, corte, marco):
    periodo = entero(parametros, "media", 2)
    ventana = entero(parametros, "ventana_divergencia")
    barras, cob = cerradas(datos, marco, periodo + 1, corte)
    medias = exponencial([b[0] for b in barras], periodo)
    bull = [None] * (periodo - 1) + [b[2] - m for b, m in zip(barras[periodo - 1:], medias)]
    bear = [None] * (periodo - 1) + [b[1] - m for b, m in zip(barras[periodo - 1:], medias)]
    picos = _pivotes(bull, ventana, 1)
    halladas = divergencias(barras, bear, bull, ventana)
    return {"media": round(medias[-1]), "bull_power": round(bull[-1], 4),
            "bull_anterior": round(bull[-2], 4), "bear_power": round(bear[-1], 4),
            "bear_anterior": round(bear[-2], 4),
            "picos_bull_crecientes": bull[picos[-1]] > bull[picos[-2]] if len(picos) >= 2 else None,
            "retroceso": bear[-1] < 0 and bear[-1] > bear[-2],
            "divergencias": halladas, "divergencia": nueva(halladas)}, cob
