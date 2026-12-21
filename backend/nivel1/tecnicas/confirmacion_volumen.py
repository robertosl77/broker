"""Confirmación por volumen (Murphy, M:7): el volumen debería crecer en el sentido del movimiento del precio.

Compara el volumen de la última barra conocida al corte con el promedio de las anteriores.
Parámetros (sin valores por defecto): `dias` para el marco 1D y `barras` para el marco 5min.
En 1D se usa el último día cerrado; en 5min, la última barra hasta el corte.
"""

from ..contrato import Omitida, cobertura, serie

NOMBRE, VERSION, MARCOS = "confirmacion_volumen", "1", ("1D", "5min")
PARAMETRO = {"1D": "dias", "5min": "barras"}
UNIDAD = {"1D": "días cerrados", "5min": "barras de 5 minutos"}


def calcular(parametros, datos, corte, marco):
    clave = PARAMETRO[marco]
    n = (parametros or {}).get(clave)
    if not isinstance(n, int) or isinstance(n, bool) or n < 1:
        raise Omitida(f"Falta el parámetro '{clave}' o no es un entero positivo.", codigo="PARAMETRO_AUSENTE")
    barras = serie(datos, marco, corte)
    requeridas = n + 1
    cob = cobertura(marco, requeridas, barras)
    if len(barras) < requeridas:
        raise Omitida(f"Hacen falta {requeridas} {UNIDAD[marco]} y hay {len(barras)}.", cob, "COBERTURA_INSUFICIENTE")
    tramo = barras[-requeridas:]
    if any(b.get("v") is None for b in tramo):
        raise Omitida(f"Faltan datos de volumen en los últimos {requeridas} {UNIDAD[marco]}.", cob, "DATOS_AUSENTES")
    anteriores, ultima = tramo[:-1], tramo[-1]
    promedio = sum(b["v"] for b in anteriores) / n
    if promedio <= 0:
        raise Omitida("No hubo volumen en el período de comparación.", cob, "SIN_VOLUMEN")
    previo = anteriores[-1]["c"]
    precio = "SUBE" if ultima["c"] > previo else "BAJA" if ultima["c"] < previo else "IGUAL"
    sobre = ultima["v"] > promedio
    if sobre and precio == "SUBE":
        confirmacion = "CONFIRMA_SUBA"
    elif sobre and precio == "BAJA":
        confirmacion = "CONFIRMA_BAJA"
    else:
        confirmacion = "SIN_CONFIRMACION"
    return {
        clave: n,
        "volumen": ultima["v"],
        "volumen_promedio": round(promedio),
        "relacion": round(ultima["v"] / promedio, 2),
        "sobre_promedio": sobre,
        "precio": precio,
        "confirmacion": confirmacion,
        "hasta": ultima["t"],
    }, cob
