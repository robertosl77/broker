"""Tercera pantalla de Elder: la última barra cerrada (E:43, págs. 241 a 243).

Es de 2 minutos, la que pide el libro para operar en el día (pág. 237, decisión 262). Sin precios minuto a minuto, de 10.

La compra espera un escalón por encima de su máximo y el stop va un escalón por debajo de su mínimo. `recorrido` es lo que mide una barra
de 10 minutos en promedio (`barras`): cuando la suba lo supera, el stop pasa al precio de compra (E:48, pág. 267)."""

from statistics import mean

from ... import velas
from ...simulation_inputs import APERTURA, minutos
from ._velas import cerradas, numero

NOMBRE, VERSION, MARCOS = "barra_previa", "1", ("10min",)
ESCALON = 1  # centavo: el menor cambio de precio que maneja Broker
BARRA_DEL_AUTOR = True  # recibe `barra_min` de la ficha de la estrategia


def calcular(parametros, datos, corte, marco):
    cantidad = int(numero(parametros, "barras"))
    barras, cob = cerradas(datos, marco, cantidad, corte)
    propia = (parametros or {}).get("barra_min")
    finas = velas.finas(datos["velas"], propia, minutos(corte) - APERTURA)
    _, minimo, maximo = (finas or barras)[-1]
    return {"minimo": minimo, "maximo": maximo, "gatillo": maximo + ESCALON, "stop": minimo - ESCALON,
            "recorrido": round(mean(b[2] - b[1] for b in barras[-cantidad:])),
            **({"barra_min": propia} if finas else {})}, cob
