"""Segunda pantalla: Estocástico lento completo (E:30, pp. 156-161; E:43, pp. 239-243).

%D rápido = cociente de sumas del rango. Es el %K lento; %D lento es su
media móvil de `suavizado` barras (fig. 30-1). Se conservan ambas líneas y
se detectan divergencias sin usar barras aún abiertas.
"""

from functools import lru_cache
from statistics import mean

from ..contrato import Omitida
from ._divergencias_elder import divergencias, nueva
from ._velas import cerradas, entero, umbrales

NOMBRE, VERSION, MARCOS = "estocastico", "2", ("10min",)


@lru_cache(maxsize=4096)
def _media(tramo):
    """Entre dos cortes casi todas las barras son las mismas (decisión 310)."""
    return mean(tramo)


def lineas(barras, periodo, suavizado):
    componentes = []
    for i in range(periodo - 1, len(barras)):
        tramo = barras[i - periodo + 1:i + 1]
        bajo, alto = min(b[1] for b in tramo), max(b[2] for b in tramo)
        componentes.append((barras[i][0] - bajo, alto - bajo))
    k = [None] * (periodo + suavizado - 2)
    for i in range(suavizado - 1, len(componentes)):
        tramo = componentes[i - suavizado + 1:i + 1]
        numerador, denominador = (sum(x) for x in zip(*tramo))
        k.append(100 * numerador / denominador if denominador > 0 else None)
    d = [None] * len(barras)
    for i in range(suavizado - 1, len(k)):
        tramo = k[i - suavizado + 1:i + 1]
        if None not in tramo:
            d[i] = _media(tuple(tramo))
    return k, d


def calcular(parametros, datos, corte, marco):
    periodo, suavizado, ventana = (entero(parametros, k, 2 if k == "periodo" else 1)
                                   for k in ("periodo", "suavizado", "ventana_divergencia"))
    sobreventa, sobrecompra = umbrales(parametros)
    requeridas = periodo + 2 * suavizado - 1
    barras, cob = cerradas(datos, marco, requeridas, corte)
    k, d = lineas(barras, periodo, suavizado)
    if k[-1] is None or d[-1] is None:
        raise Omitida("El rango de precios no permite calcular ambas líneas del Estocástico.", cob, "SIN_VARIACION")
    ks, ds = k[-1], d[-1]
    zona = "SOBREVENTA" if max(ks, ds) < sobreventa else "SOBRECOMPRA" if min(ks, ds) >= sobrecompra else "MEDIA"
    halladas = divergencias(barras, d, d, ventana, sobreventa, sobrecompra)
    return {"valor": round(ds, 2), "anterior": round(d[-2], 2) if d[-2] is not None else None,
            "k": round(ks, 2), "d": round(ds, 2), "sobreventa": sobreventa, "sobrecompra": sobrecompra,
            "zona": zona, "divergencias": halladas, "divergencia": nueva(halladas)}, cob
