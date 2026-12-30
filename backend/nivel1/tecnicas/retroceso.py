"""Retroceso dentro de la suba (Murphy): del último mínimo importante al máximo que vino después, y qué precio devuelve parte de esa suba.

Parámetros: dias (cuántas ruedas de cada lado confirman un mínimo), compra_pct (qué parte devuelve en el precio de compra), espera_pct (hasta
dónde puede haber cerrado ayer) y limite_pct (más que eso ya no es un retroceso). `minimos` son todos los confirmados, con el día en que
se confirmó cada uno: con ellos sube el stop."""

from ..contrato import Omitida, cobertura, serie
from ._diarias import entero, extremos_locales, ruedas

NOMBRE, VERSION, MARCOS = "retroceso", "1", ("1D",)


def calcular(parametros, datos, corte, marco):
    lados = entero(parametros, "dias")
    partes = [(parametros or {}).get(k) for k in ("compra_pct", "espera_pct", "limite_pct")]
    if any(isinstance(x, bool) or not isinstance(x, (int, float)) or not 0 < x < 100 for x in partes):
        raise Omitida("Faltan 'compra_pct', 'espera_pct' o 'limite_pct' (entre 0 y 100).", codigo="PARAMETRO_AUSENTE")
    dias = ruedas(datos, marco, corte)
    cob, bajos = cobertura(marco, 2 * lados + 1, serie(datos, marco, corte)), [d[1] for d in dias]
    minimos = extremos_locales(bajos, lados, min)
    if not minimos:
        raise Omitida("Todavía no hay un mínimo confirmado.", cob, "COBERTURA_INSUFICIENTE")
    j = minimos[-1][0]
    minimo, maximo, cierre = bajos[j], max(d[2] for d in dias[j:]), dias[-1][3]
    compra, espera, limite = (round(maximo - x / 100 * (maximo - minimo)) for x in partes)
    return {"minimo": minimo, "dia_minimo": dias[j][0], "maximo": maximo, "cierre_anterior": cierre, "nivel": compra, "espera": espera, "limite": limite,
            "minimos": [[dias[k][0], bajos[i]] for i, k in minimos]}, cob
