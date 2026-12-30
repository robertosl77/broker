"""Tendencia de las semanas (Murphy): sube si el último pico y el último valle son más altos que los anteriores y el cierre no perforó ese valle.

Un pico es el máximo de una semana mayor que el de las `semanas` de cada lado; un valle, lo mismo con los mínimos. Solo cuentan las
semanas terminadas. Parámetro: semanas (cuántas de cada lado confirman)."""

from datetime import date

from ..contrato import Omitida, cobertura, serie
from ._diarias import entero, extremos_locales, ruedas

NOMBRE, VERSION, MARCOS = "tendencia_semanal", "1", ("1D",)


def _semana(dia):
    return date.fromisoformat(dia).isocalendar()[:2]


def calcular(parametros, datos, corte, marco):
    lados = entero(parametros, "semanas")
    dias, semanas = ruedas(datos, marco, corte), {}
    for dia, bajo, alto, cierre in dias:
        if _semana(dia) == _semana(corte[:10]):
            break  # la semana en curso no terminó
        previa = semanas.get(_semana(dia))
        semanas[_semana(dia)] = (min(bajo, previa[0]), max(alto, previa[1]), cierre) if previa else (bajo, alto, cierre)
    cob = cobertura(marco, 10 * (2 * lados + 1), serie(datos, marco, corte))
    bajos, altos, cierres = (list(x) for x in zip(*semanas.values())) if semanas else ([], [], [])
    valles, picos = [bajos[j] for j, _ in extremos_locales(bajos, lados, min)][-2:], [altos[j] for j, _ in extremos_locales(altos, lados, max)][-2:]
    if len(valles) < 2 or len(picos) < 2:
        raise Omitida("Todavía no hay dos picos y dos valles semanales para comparar.", cob, "COBERTURA_INSUFICIENTE")
    sube_todo, perforado = picos[1] > picos[0] and valles[1] > valles[0], cierres[-1] <= valles[1]
    baja_todo = picos[1] < picos[0] and valles[1] < valles[0]
    return {"tendencia": "ALCISTA" if sube_todo and not perforado else "BAJISTA" if baja_todo else "LATERAL", "picos": picos, "valles": valles,
            "cierre": cierres[-1], "perforo_el_valle": perforado}, cob
