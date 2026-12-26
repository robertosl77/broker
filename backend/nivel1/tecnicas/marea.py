"""Primera pantalla (E:43, pp. 237-239): pendiente EMA13 o histograma MACD
en 60 minutos. Se conserva la EMA como elección inicial de Broker. La misma
marea llega a N2 y al código de salida N3 ya existente.
"""

from ..contrato import Omitida
from ._velas import cerradas, entero
from .medias_intradia import exponencial

NOMBRE, VERSION, MARCOS = "marea", "2", ("60min",)


def _pendiente(antes, ahora):
    return "SUBE" if ahora > antes else "BAJA" if ahora < antes else "PLANA"


def histograma(cierres, rapida, lenta, senal):
    if len(cierres) < lenta + senal:
        return []
    corta, larga = exponencial(cierres, rapida)[lenta - rapida:], exponencial(cierres, lenta)
    linea = [a - b for a, b in zip(corta, larga)]
    return [a - b for a, b in zip(linea[senal - 1:], exponencial(linea, senal))]


def calcular(parametros, datos, corte, marco):
    periodo = entero(parametros, "media", 2)
    modo = parametros.get("indicador", "ema")
    if modo not in ("ema", "macd"):
        raise Omitida("Indicador de marea inválido.", codigo="PARAMETRO_INVALIDO")
    try:
        rapida, lenta, senal = (entero(parametros, k) for k in ("macd_rapida", "macd_lenta", "macd_senal"))
        if rapida >= lenta:
            raise Omitida("La media rápida MACD debe ser menor que la lenta.", codigo="PARAMETRO_INVALIDO")
        macd_valido = True
    except Omitida:
        if modo == "macd":
            raise
        # Un parámetro incorrecto de una alternativa no seleccionada no invalida la EMA.
        macd_valido = False
    requeridas = max(periodo + 1, lenta + senal) if modo == "macd" else periodo + 1
    barras, cob = cerradas(datos, marco, requeridas, corte)
    cierres = [b[0] for b in barras]
    media = exponencial(cierres, periodo)
    antes, ahora = media[-2:]
    hist = histograma(cierres, rapida, lenta, senal) if macd_valido else []
    marea_ema = _pendiente(antes, ahora)
    marea_macd = _pendiente(hist[-2], hist[-1]) if hist else None
    return {"media": round(ahora), "media_anterior": round(antes), "periodo": periodo,
            "indicador": modo, "marea": marea_macd if modo == "macd" else marea_ema,
            "marea_ema": marea_ema, "marea_macd": marea_macd,
            "histograma": round(hist[-1], 4) if hist else None,
            "histograma_anterior": round(hist[-2], 4) if hist else None}, cob
