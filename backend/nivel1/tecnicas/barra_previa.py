"""Tercera pantalla de Elder: la última barra cerrada de 10 minutos (E:43, págs. 241 a 243).

La compra espera un escalón por encima de su máximo y el stop va un escalón por debajo de su mínimo. `recorrido` es lo que mide una barra
en promedio (`barras`): cuando la suba lo supera, el stop pasa al precio de compra (E:48, pág. 267)."""

from statistics import mean

from ._velas import cerradas, numero

NOMBRE, VERSION, MARCOS = "barra_previa", "1", ("10min",)
ESCALON = 1  # centavo: el menor cambio de precio que maneja Broker


def calcular(parametros, datos, corte, marco):
    cantidad = int(numero(parametros, "barras"))
    barras, cob = cerradas(datos, marco, cantidad, corte)
    _, minimo, maximo = barras[-1]
    return {"minimo": minimo, "maximo": maximo, "gatillo": maximo + ESCALON, "stop": minimo - ESCALON,
            "recorrido": round(mean(b[2] - b[1] for b in barras[-cantidad:]))}, cob
