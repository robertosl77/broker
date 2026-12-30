"""Ruptura del máximo de las últimas semanas (Murphy, regla de las cuatro semanas): ayer cerró por encima del máximo de las `dias` ruedas anteriores.

`recorrido` es lo que hay entre el mínimo y el máximo de las últimas `dias_recorrido` ruedas: con eso se mide cuánto puede dar la suba."""

from ..contrato import Omitida, cobertura, serie
from ._diarias import entero, ruedas

NOMBRE, VERSION, MARCOS = "ruptura_semanas", "1", ("1D",)


def calcular(parametros, datos, corte, marco):
    dias, largo = entero(parametros, "dias", 2), entero(parametros, "dias_recorrido", 2)
    barras, necesarias = ruedas(datos, marco, corte), max(dias + 1, largo)
    cob = cobertura(marco, necesarias, serie(datos, marco, corte))
    if len(barras) < necesarias:
        raise Omitida(f"Hacen falta {necesarias} ruedas y hay {len(barras)}.", cob, "COBERTURA_INSUFICIENTE")
    previas, cierre = barras[-dias - 1:-1], barras[-1][3]
    maximo, minimo = max(b[2] for b in previas), min(b[1] for b in previas)
    return {"dias": dias, "maximo": maximo, "minimo": minimo, "cierre_anterior": cierre, "rompio": cierre > maximo,
            "recorrido": max(b[2] for b in barras[-largo:]) - min(b[1] for b in barras[-largo:])}, cob
