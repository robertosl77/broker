"""Contrato común de las técnicas del nivel 1 (pendiente de validación del titular, decisión 52).

Solicitud (misma forma con datos simulados o reales; importes en centavos):
  {"tecnica": id, "parametros": {...}, "corte": ISO con zona,
   "instrumento": {"simbolo", "moneda"},
   "datos": {"ultimo": {"precio", "hora"},
             "intradiaria": {"marco": "5min", "barras": [{"t", "c", "v", "va"}]},
             "anual": {"marco": "1D", "normalizada": bool, "version", "barras": [{"t", "c"}]},
             "larga": como "anual", con varios años resumidos por semana y por mes (opcional, decisión 179),
             "velas": barras de 10 minutos y de una hora, con ruedas anteriores (`velas.py`, opcional, decisión 191),
             "alcance_historico": escalar de alcance a esta hora de ruedas anteriores (opcional; decisión 198),
             "grafo": {"referencia": ...} | None}}
Respuesta:
  {"tecnica", "version", "marco", "parametros", "corte", "instrumento",
   "estado": VALIDO | OMITIDO | FALLIDO, "incidencia": bool, "codigo", "motivo",
   "cobertura", "resultado", "referencias_evidencia"}
Todo estado distinto de VALIDO es una incidencia para el log central. La gravedad no la decide la técnica:
depende de si la estrategia la declara obligatoria o complementaria (docs/fichas/informacion_incompleta.md).
"""

from datetime import datetime

VALIDO, OMITIDO, FALLIDO = "VALIDO", "OMITIDO", "FALLIDO"
MARCO_DATOS = {"1D": "anual", "5min": "intradiaria"}


class Omitida(Exception):
    """La técnica no pudo calcularse con lo disponible; el motivo se informa, nunca se inventa."""

    def __init__(self, motivo, cobertura=None, codigo="DATOS_AUSENTES"):
        super().__init__(motivo)
        self.motivo = motivo
        self.cobertura = cobertura
        self.codigo = codigo


def instante(texto):
    return datetime.fromisoformat(texto)


def serie(datos, marco, corte):
    """Barras del marco conocidas al corte: nunca información posterior.

    1D: solo días anteriores al del corte (barras cerradas). 5min: hasta el instante del corte.
    """
    bloque = (datos or {}).get(MARCO_DATOS.get(marco, ""))
    if not bloque or bloque.get("marco") != marco:
        raise Omitida(f"No hay datos en el marco {marco}.", codigo="DATOS_AUSENTES")
    limite = instante(corte)
    barras = bloque.get("barras") or []
    if marco == "1D":
        return [b for b in barras if b["t"][:10] < limite.date().isoformat()]
    return [b for b in barras if instante(b["t"]) <= limite]


def serie_larga(datos, corte):
    """Cierres diarios anteriores al corte con toda la historia disponible (`larga`, decisión 179), para agrupar por semana o por mes.
    Sin ella, los del último año."""
    larga = (datos or {}).get("larga")
    return serie({**datos, "anual": larga} if larga else datos, "1D", corte)


def cobertura(marco, requeridas, barras):
    return {
        "marco": marco,
        "requeridas": requeridas,
        "disponibles": len(barras),
        "desde": barras[0]["t"] if barras else None,
        "hasta": barras[-1]["t"] if barras else None,
    }


def respuesta(solicitud, version, marco, estado, motivo=None, cob=None, resultado=None, codigo=None):
    return {
        "tecnica": solicitud.get("tecnica"),
        "version": version,
        "marco": marco,
        "parametros": solicitud.get("parametros"),
        "corte": solicitud.get("corte"),
        "instrumento": (solicitud.get("instrumento") or {}).get("simbolo"),
        "estado": estado,
        "incidencia": estado != VALIDO,
        "codigo": codigo,
        "motivo": motivo,
        "cobertura": cob,
        "resultado": resultado,
        "referencias_evidencia": [],
    }
