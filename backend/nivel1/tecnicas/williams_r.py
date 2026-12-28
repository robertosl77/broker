"""Williams %R (E:29, pp. 151-156; E:43, p. 240).
Escala del libro: 0 arriba (sobrecompra), 100 abajo (sobreventa); 5 barras
en triple pantalla, no 7 de su ejemplo genérico. Divergencias con escala invertida.
"""

from ..contrato import Omitida
from ._divergencias_elder import divergencias, nueva
from ._velas import cerradas, entero, umbrales

NOMBRE, VERSION, MARCOS = "williams_r", "1", ("10min",)


def calcular(parametros, datos, corte, marco):
    periodo = entero(parametros, "periodo", 2)
    ventana = entero(parametros, "ventana_divergencia")
    # En Williams los números crecen hacia abajo; se validan en el orden inverso.
    compra, venta = umbrales({"sobreventa": parametros.get("sobrecompra"), "sobrecompra": parametros.get("sobreventa")})
    barras, cob = cerradas(datos, marco, periodo + 1, corte)
    valores = [None] * (periodo - 1)
    for i in range(periodo - 1, len(barras)):
        tramo = barras[i - periodo + 1:i + 1]
        bajo, alto = min(b[1] for b in tramo), max(b[2] for b in tramo)
        valores.append(100 * (alto - barras[i][0]) / (alto - bajo) if alto > bajo else None)
    if valores[-1] is None:
        raise Omitida("El rango de precios no permite calcular Williams %R.", cob, "SIN_VARIACION")
    normal = [100 - v if v is not None else None for v in valores]
    halladas = divergencias(barras, normal, normal, ventana, 100 - venta, 100 - compra)
    for d in halladas:
        for k in ("oscilador_primero", "oscilador_segundo"):
            d[k] = round(100 - d[k], 4)
    valor = valores[-1]
    return {"valor": round(valor, 2), "anterior": round(valores[-2], 2) if valores[-2] is not None else None,
            "sobreventa": venta, "sobrecompra": compra,
            "zona": "SOBREVENTA" if valor > venta else "SOBRECOMPRA" if valor <= compra else "MEDIA",
            "divergencias": halladas, "divergencia": nueva(halladas)}, cob
