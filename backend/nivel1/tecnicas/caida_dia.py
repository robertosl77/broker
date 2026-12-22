"""Caída en el día (Connors, C:VIII): la acción cerró ayer en su mínimo de varios días y hoy cae un tanto por ciento más.

Parámetros: dias (cuántos cierres se miran para decir que es un mínimo) y caida_pct (cuánto más tiene que caer hoy).
"""

from ..contrato import Omitida, cobertura, serie

NOMBRE, VERSION, MARCOS = "caida_dia", "1", ("1D",)


def calcular(parametros, datos, corte, marco):
    dias, caida = (parametros or {}).get("dias"), (parametros or {}).get("caida_pct")
    if not isinstance(dias, int) or isinstance(dias, bool) or dias < 2 or not isinstance(caida, (int, float)) or not 0 < caida < 100:
        raise Omitida("Falta 'dias' (2 o más) o 'caida_pct' (entre 0 y 100).", codigo="PARAMETRO_AUSENTE")
    barras = serie(datos, marco, corte)
    cob = cobertura(marco, dias, barras)
    if len(barras) < dias:
        raise Omitida(f"Hacen falta {dias} cierres diarios y hay {len(barras)}.", cob, "COBERTURA_INSUFICIENTE")
    precio = ((datos or {}).get("ultimo") or {}).get("precio")
    if precio is None:
        raise Omitida("No hay último valor de la acción.", cob, "ULTIMO_AUSENTE")
    cierres = [b["c"] for b in barras[-dias:]]
    previo, limite = cierres[-1], round(cierres[-1] * (1 - caida / 100))
    return {"ultimo": precio, "cierre_anterior": previo, "dias": dias, "minimo": min(cierres), "en_minimo": previo == min(cierres),
            "limite": limite, "variacion_pct": round(100 * (precio / previo - 1), 2), "alcanzada": precio <= limite}, cob
