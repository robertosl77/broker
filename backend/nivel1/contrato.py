"""Contrato común de las técnicas del nivel 1 (pendiente de validación del titular, decisión 52).

Solicitud (misma forma con datos simulados o reales; importes en centavos):
  {"tecnica": id, "parametros": {...}, "corte": ISO con zona,
   "instrumento": {"simbolo", "moneda"},
   "datos": {"ultimo": {"precio", "hora"},
             "intradiaria": {"marco": "5min", "barras": [{"t", "c", "v"}]},
             "anual": {"marco": "1D", "normalizada": bool, "version", "barras": [{"t", "c"}]},
             "grafo": {"referencia": ...} | None}}
Respuesta:
  {"tecnica", "version", "marco", "parametros", "corte", "instrumento",
   "estado": VALIDO | OMITIDO | FALLIDO, "motivo", "cobertura", "resultado",
   "referencias_evidencia"}
"""

from datetime import datetime

VALIDO, OMITIDO, FALLIDO = "VALIDO", "OMITIDO", "FALLIDO"
MARCO_DATOS = {"1D": "anual", "5min": "intradiaria"}


class Omitida(Exception):
    """La técnica no pudo calcularse con lo disponible; el motivo se informa, nunca se inventa."""

    def __init__(self, motivo, cobertura=None):
        super().__init__(motivo)
        self.motivo = motivo
        self.cobertura = cobertura


def instante(texto):
    return datetime.fromisoformat(texto)


def serie(datos, marco, corte):
    """Barras del marco conocidas al corte: nunca información posterior.

    1D: solo días anteriores al del corte (barras cerradas). 5min: hasta el instante del corte.
    """
    bloque = (datos or {}).get(MARCO_DATOS.get(marco, ""))
    if not bloque or bloque.get("marco") != marco:
        raise Omitida(f"No hay datos en el marco {marco}.")
    limite = instante(corte)
    barras = bloque.get("barras") or []
    if marco == "1D":
        return [b for b in barras if b["t"][:10] < limite.date().isoformat()]
    return [b for b in barras if instante(b["t"]) <= limite]


def cobertura(marco, requeridas, barras):
    return {
        "marco": marco,
        "requeridas": requeridas,
        "disponibles": len(barras),
        "desde": barras[0]["t"] if barras else None,
        "hasta": barras[-1]["t"] if barras else None,
    }


def respuesta(solicitud, version, marco, estado, motivo=None, cob=None, resultado=None):
    return {
        "tecnica": solicitud.get("tecnica"),
        "version": version,
        "marco": marco,
        "parametros": solicitud.get("parametros"),
        "corte": solicitud.get("corte"),
        "instrumento": (solicitud.get("instrumento") or {}).get("simbolo"),
        "estado": estado,
        "motivo": motivo,
        "cobertura": cob,
        "resultado": resultado,
        "referencias_evidencia": [],
    }
