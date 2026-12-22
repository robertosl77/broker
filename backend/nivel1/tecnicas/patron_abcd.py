"""Patrón ABCD (Aziz, A:7, estrategia 1): sube de A a un nuevo máximo del día (B), retrocede hasta C sin perder A, y si C
aguanta se espera otra suba hasta B o más (D).

B es el cierre más alto de la rueda hasta el corte (si es el último, todavía no hay retroceso); A, el más bajo antes de B; C, el
más bajo después de B. SOSTENIDO: pasaron al menos `barras_sosten` barras desde C sin hacer un mínimo nuevo.
Parámetro (sin valor por defecto): `barras_sosten`.
"""

from ..contrato import Omitida, cobertura, serie
from .vwap import del_dia

NOMBRE, VERSION, MARCOS = "patron_abcd", "1", ("5min",)
SIN_PATRON = {"estado": "SIN_PATRON", "a": None, "b": None, "c": None}


def calcular(parametros, datos, corte, marco):
    sosten = (parametros or {}).get("barras_sosten")
    if not isinstance(sosten, int) or isinstance(sosten, bool) or sosten < 1:
        raise Omitida("Falta el parámetro 'barras_sosten' o no es un entero positivo.", codigo="PARAMETRO_AUSENTE")
    barras = del_dia(serie(datos, marco, corte), corte)
    minimo = sosten + 3
    cob = cobertura(marco, minimo, barras)
    if len(barras) < minimo:
        raise Omitida(f"Hacen falta al menos {minimo} barras y hay {len(barras)}.", cob, "COBERTURA_INSUFICIENTE")
    cierres = [b["c"] for b in barras]
    b = max(range(len(cierres)), key=lambda i: (cierres[i], i))  # a igual precio, el más reciente
    if b == 0 or b == len(cierres) - 1:
        return dict(SIN_PATRON), cob
    a = min(range(b), key=lambda i: cierres[i])
    c = min(range(b + 1, len(cierres)), key=lambda i: (cierres[i], i))  # a igual precio, el primero: el resto lo sostuvo
    if not cierres[a] < cierres[c] < cierres[b]:
        return dict(SIN_PATRON), cob
    return {
        "estado": "SOSTENIDO" if len(cierres) - 1 - c >= sosten else "FORMANDOSE",
        **{k: {"valor": cierres[i], "t": barras[i]["t"]} for k, i in (("a", a), ("b", b), ("c", c))},
    }, cob
