"""El gráfico semanal de cada empresa (decisión 180): los mismos cierres por semana y la misma tendencia «1W» del nivel 1.

Se calcula al mostrar el corte y no se guarda en él. Usa solo días cerrados anteriores a ese corte: la última semana puede estar en curso.
"""

from .nivel1 import contrato, ejecutor
from .nivel1.tecnicas.tendencia import agrupar
from .simulation_inputs import ZONA, datos_nivel1

TENDENCIA = {"id": "tendencia", "modulo_ref": "tendencia"}


def de_empresa(asset, stamp, config):
    corte, datos = stamp.replace(" ", "T") + ":00" + ZONA, datos_nivel1(asset, stamp)
    semanas = agrupar(contrato.serie_larga(datos, corte), "1W")
    r = ejecutor.ejecutar({"tecnica": "tendencia", "corte": corte, "datos": datos, "instrumento": {"simbolo": asset["symbol"]},
                           "parametros": ejecutor.parametros({}, TENDENCIA, config)}, "1W")
    salida = {"days": [b["t"][:10] for b in semanas], "closes": [b["c"] for b in semanas], "trend": None, "reason": r["motivo"]}
    if t := r["resultado"]:
        lugar = {b["t"]: i for i, b in enumerate(semanas)}
        salida["trend"] = {"kind": t["tendencia"].lower(), "broken": t["rota"], "support": t["soporte"]["valor"], "resistance": t["resistencia"]["valor"],
                           "highs": [lugar[p["t"]] for p in t["maximos"]], "lows": [lugar[p["t"]] for p in t["minimos"]]}
    return salida


def agregar(data, stamp, config):
    """El corte con `weekly` en cada empresa que tenga historia diaria."""
    if not data.get("assets"):
        return data
    return {**data, "assets": [{**a, "weekly": de_empresa(a, stamp, config)} if a.get("prices") and len(a.get("annual") or ()) > 1 else a
                               for a in data["assets"]]}
