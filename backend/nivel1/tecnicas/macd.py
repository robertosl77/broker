"""MACD de Appel sobre cierres diarios (Murphy, M:10).

Parámetros obligatorios, sin valores por defecto: rapida, lenta y senal (enteros, rapida < lenta).
Medias exponenciales con factor 2 / (n + 1), iniciadas con la media simple de los primeros n valores.
Importes en centavos, como el resto del contrato. Solo días cerrados anteriores al corte.
"""

from ..contrato import Omitida, cobertura, serie

NOMBRE, VERSION, MARCOS = "macd", "1", ("1D",)


def exponencial(valores, n):
    """Media exponencial desde el primer valor calculable (índice n - 1 de la entrada)."""
    k = 2 / (n + 1)
    media = sum(valores[:n]) / n
    salida = [media]
    for v in valores[n:]:
        media = v * k + media * (1 - k)
        salida.append(media)
    return salida


def _entero_positivo(x):
    return isinstance(x, int) and not isinstance(x, bool) and x > 0


def _cruce(anterior, actual):
    if anterior is None:
        return None
    if anterior <= 0 < actual:
        return "ALCISTA"
    if anterior >= 0 > actual:
        return "BAJISTA"
    return None


def calcular(parametros, datos, corte, marco):
    parametros = parametros or {}
    rapida, lenta, senal = (parametros.get(k) for k in ("rapida", "lenta", "senal"))
    if not all(_entero_positivo(x) for x in (rapida, lenta, senal)):
        raise Omitida("Faltan los parámetros 'rapida', 'lenta' y 'senal' o no son enteros positivos.",
                      codigo="PARAMETRO_AUSENTE")
    if rapida >= lenta:
        raise Omitida("La media 'rapida' tiene que ser más corta que la 'lenta'.", codigo="PARAMETRO_INVALIDO")
    barras = serie(datos, marco, corte)
    requeridas = lenta + senal - 1
    cob = cobertura(marco, requeridas, barras)
    if len(barras) < requeridas:
        raise Omitida(f"Hacen falta {requeridas} cierres diarios y hay {len(barras)}.", cob, "COBERTURA_INSUFICIENTE")
    cierres = [b["c"] for b in barras]
    corta = exponencial(cierres, rapida)[lenta - rapida:]  # alineada con la lenta
    larga = exponencial(cierres, lenta)
    linea = [a - b for a, b in zip(corta, larga, strict=True)]
    senales = exponencial(linea, senal)
    histograma = [m - s for m, s in zip(linea[senal - 1:], senales, strict=True)]
    actual, anterior = histograma[-1], (histograma[-2] if len(histograma) > 1 else None)
    linea_ant = linea[-2] if len(linea) > 1 else None
    sentido = None
    if anterior is not None:
        sentido = "AMPLIA" if abs(actual) > abs(anterior) else "REDUCE" if abs(actual) < abs(anterior) else "IGUAL"
    return {
        "rapida": rapida, "lenta": lenta, "senal": senal,
        "macd": round(linea[-1]),
        "macd_senal": round(senales[-1]),
        "histograma": round(actual),
        "histograma_anterior": round(anterior) if anterior is not None else None,
        "histograma_sentido": sentido,
        "posicion": "SOBRE_SENAL" if actual > 0 else "BAJO_SENAL" if actual < 0 else "EN_SENAL",
        "linea_cero": "ARRIBA" if linea[-1] > 0 else "ABAJO" if linea[-1] < 0 else "EN_CERO",
        "cruce_senal": _cruce(anterior, actual),
        "cruce_cero": _cruce(linea_ant, linea[-1]),
        "hasta": barras[-1]["t"],
    }, cob
