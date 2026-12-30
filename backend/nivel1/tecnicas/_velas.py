"""Lo común de las técnicas de Elder: leer las barras cerradas de 10 minutos o de una hora (velas.py)."""

from ... import velas
from ..contrato import Omitida
from ...simulation_inputs import indice_barra

NOMBRE_MARCO = {"10min": "10 minutos", "60min": "una hora"}


def cerradas(datos, marco, requeridas, corte=None):
    """(barras, cobertura). Con menos de las que hacen falta no se calcula: se avisa."""
    bloque = (datos or {}).get("velas")
    if not bloque:
        raise Omitida(f"No hay barras de {NOMBRE_MARCO[marco]}.")
    if corte is not None:
        hasta = indice_barra(corte) + 1
        bloque = {**bloque, **{k: bloque[k][:hasta] for k in ("precios", "minimos", "maximos")}}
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


def entero(parametros, clave, minimo=1):
    valor = numero(parametros, clave, minimo)
    if not isinstance(valor, int):
        raise Omitida(f"El parámetro '{clave}' debe ser entero.", codigo="PARAMETRO_INVALIDO")
    return valor


def umbrales(parametros):
    inferior, superior = ((parametros or {}).get(k) for k in ("sobreventa", "sobrecompra"))
    if not all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in (inferior, superior)) or not 0 <= inferior < superior <= 100:
        raise Omitida("Umbrales inválidos: se requieren dos niveles ordenados entre 0 y 100.", codigo="PARAMETRO_INVALIDO")
    return inferior, superior
