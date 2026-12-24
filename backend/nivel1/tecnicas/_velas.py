"""Lo común de las técnicas de Elder: leer las barras cerradas de 10 minutos o de una hora (velas.py)."""

from ... import velas
from ..contrato import Omitida

NOMBRE_MARCO = {"10min": "10 minutos", "60min": "una hora"}


def cerradas(datos, marco, requeridas):
    """(barras, cobertura). Con menos de las que hacen falta no se calcula: se avisa."""
    bloque = (datos or {}).get("velas")
    if not bloque:
        raise Omitida(f"No hay barras de {NOMBRE_MARCO[marco]}.")
    barras = velas.barras(bloque, marco)
    cob = {"marco": marco, "requeridas": requeridas, "disponibles": len(barras), "desde": None, "hasta": None}
    if len(barras) < requeridas:
        raise Omitida(f"Hacen falta {requeridas} barras de {NOMBRE_MARCO[marco]} y hay {len(barras)}: todavía no se guardaron ruedas "
                      "anteriores suficientes.", cob, "COBERTURA_INSUFICIENTE")
    return barras, cob


def numero(parametros, clave, minimo=1):
    valor = (parametros or {}).get(clave)
    if isinstance(valor, bool) or not isinstance(valor, (int, float)) or valor < minimo:
        raise Omitida(f"Falta el parámetro '{clave}' o no es válido.", codigo="PARAMETRO_AUSENTE")
    return valor
