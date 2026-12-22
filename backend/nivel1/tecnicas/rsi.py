"""Índice de fuerza relativa de Wilder (Murphy, M:10).

Parámetros: periodo (obligatorio, sin valor por defecto); sobreventa y sobrecompra (opcionales: si
faltan, se informa el valor sin zona). Usa los cierres conocidos al corte del marco pedido: en 1D solo
días cerrados; en 5min las barras hasta el corte.
Divergencia: el precio hace un máximo más alto y el RSI uno más bajo, y el primero estaba en sobrecompra (BAJISTA); o un mínimo
más bajo con el RSI más alto, el primero en sobreventa (ALCISTA). Compara los dos últimos máximos o mínimos confirmados de la
técnica de tendencia (su `ventana`); sin ella no se informa.
"""

from itertools import pairwise

from ..contrato import Omitida, cobertura, serie
from .tendencia import pivotes

NOMBRE, VERSION, MARCOS = "rsi", "1", ("1D", "5min")
COMPARTIDOS = {"ventana": ("tendencia", "ventana")}


def _entero_positivo(x):
    return isinstance(x, int) and not isinstance(x, bool) and x > 0


def _umbral(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool) and 0 <= x <= 100


def wilder(cierres, periodo):
    """Serie de RSI desde el primer valor calculable. Primera media simple, después suavizado de Wilder."""
    cambios = [b - a for a, b in pairwise(cierres)]
    subas = [max(x, 0) for x in cambios]
    bajas = [max(-x, 0) for x in cambios]
    media_suba = sum(subas[:periodo]) / periodo
    media_baja = sum(bajas[:periodo]) / periodo
    valores = [_rsi(media_suba, media_baja)]
    for s, b in zip(subas[periodo:], bajas[periodo:]):
        media_suba = (media_suba * (periodo - 1) + s) / periodo
        media_baja = (media_baja * (periodo - 1) + b) / periodo
        valores.append(_rsi(media_suba, media_baja))
    return valores


def _rsi(media_suba, media_baja):
    if media_suba == 0 and media_baja == 0:
        return None  # sin variación: no hay fuerza relativa que medir
    if media_baja == 0:
        return 100.0
    return 100 - 100 / (1 + media_suba / media_baja)


def zona(valor, sobreventa, sobrecompra):
    if sobreventa is None or sobrecompra is None:
        return None
    if valor <= sobreventa:
        return "SOBREVENTA"
    if valor >= sobrecompra:
        return "SOBRECOMPRA"
    return "NEUTRAL"


def divergencia(cierres, valores, ventana, sobreventa, sobrecompra):
    """BAJISTA, ALCISTA o None, con los dos últimos máximos (o mínimos). Si están las dos, vale la más reciente."""
    if not ventana or sobreventa is None:
        return None
    corrido = len(cierres) - len(valores)  # el RSI empieza después: cierres[i] se corresponde con valores[i - corrido]
    altos, bajos = pivotes(cierres, ventana)
    halladas = []
    for puntos, signo, umbral, nombre in ((altos, 1, sobrecompra, "BAJISTA"), (bajos, -1, sobreventa, "ALCISTA")):
        if len(puntos) < 2 or puntos[-2] < corrido:
            continue
        i, j = puntos[-2:]
        a, b = valores[i - corrido], valores[j - corrido]
        if None not in (a, b) and signo * cierres[j] > signo * cierres[i] and signo * b < signo * a and signo * a >= signo * umbral:
            halladas.append((j, nombre))
    return max(halladas)[1] if halladas else None


def calcular(parametros, datos, corte, marco):
    parametros = parametros or {}
    periodo = parametros.get("periodo")
    if not _entero_positivo(periodo):
        raise Omitida("Falta el parámetro 'periodo' o no es un entero positivo.", codigo="PARAMETRO_AUSENTE")
    sobreventa, sobrecompra = parametros.get("sobreventa"), parametros.get("sobrecompra")
    if (sobreventa is None) != (sobrecompra is None) or (
        sobreventa is not None and not (_umbral(sobreventa) and _umbral(sobrecompra) and sobreventa < sobrecompra)
    ):
        raise Omitida(
            "Los umbrales 'sobreventa' y 'sobrecompra' van juntos, entre 0 y 100, y sobreventa menor que sobrecompra.",
            codigo="PARAMETRO_INVALIDO",
        )
    barras = serie(datos, marco, corte)
    requeridas = periodo + 1
    cob = cobertura(marco, requeridas, barras)
    if len(barras) < requeridas:
        unidad = "cierres diarios" if marco == "1D" else "barras de 5 minutos"
        raise Omitida(f"Hacen falta {requeridas} {unidad} y hay {len(barras)}.", cob, "COBERTURA_INSUFICIENTE")
    cierres = [b["c"] for b in barras]
    valores = wilder(cierres, periodo)
    if valores[-1] is None:
        raise Omitida(f"El precio no varió en las últimas {requeridas} barras.", cob, "SIN_VARIACION")
    actual = round(valores[-1], 2)
    anterior = round(valores[-2], 2) if len(valores) > 1 and valores[-2] is not None else None
    sentido = None
    if anterior is not None:
        sentido = "SUBE" if actual > anterior else "BAJA" if actual < anterior else "IGUAL"
    return {
        "periodo": periodo,
        "rsi": actual,
        "rsi_anterior": anterior,
        "sentido": sentido,
        "zona": zona(actual, sobreventa, sobrecompra),
        "divergencia": divergencia(cierres, valores, parametros.get("ventana"), sobreventa, sobrecompra),
        "umbrales": {"sobreventa": sobreventa, "sobrecompra": sobrecompra} if sobreventa is not None else None,
        "hasta": barras[-1]["t"],
    }, cob
