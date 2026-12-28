"""Los gráficos semanal y mensual de cada empresa (decisiones 180 y 181): los mismos cierres y la misma tendencia «1W» y «1M» del nivel 1.

Se calcula al mostrar el corte y no se guarda en él. Usa solo días cerrados anteriores a ese corte: la última semana o el último mes pueden
estar en curso.
"""

from .nivel1 import contrato, ejecutor
from .nivel1.tecnicas.tendencia import agrupar
from .simulation_inputs import ZONA, datos_nivel1

TENDENCIA = {"id": "tendencia", "modulo_ref": "tendencia"}


def de_empresa(asset, stamp, config, marco, datos=None):
    corte, datos = stamp.replace(" ", "T") + ":00" + ZONA, datos or datos_nivel1(asset, stamp)
    periodos = agrupar(contrato.serie_larga(datos, corte), marco)
    r = ejecutor.ejecutar({"tecnica": "tendencia", "corte": corte, "datos": datos, "instrumento": {"simbolo": asset["symbol"]},
                           "parametros": ejecutor.parametros({}, TENDENCIA, config)}, marco)
    salida = {"days": [b["t"][:10] for b in periodos], "closes": [b["c"] for b in periodos], "trend": None, "reason": r["motivo"]}
    if t := r["resultado"]:
        lugar = {b["t"]: i for i, b in enumerate(periodos)}
        salida["trend"] = {"kind": t["tendencia"].lower(), "broken": t["rota"], "support": t["soporte"]["valor"], "resistance": t["resistencia"]["valor"],
                           "highs": [lugar[p["t"]] for p in t["maximos"]], "lows": [lugar[p["t"]] for p in t["minimos"]]}
    return salida


def agregar(data, stamp, config):
    """El corte con `weekly` y `monthly` en cada empresa que tenga historia diaria."""
    if not data.get("assets"):
        return data

    def completa(a):
        if not a.get("prices") or len(a.get("annual") or ()) < 2:
            return a
        datos = datos_nivel1(a, stamp)
        return {**a, "weekly": de_empresa(a, stamp, config, "1W", datos), "monthly": de_empresa(a, stamp, config, "1M", datos)}

    return {**data, "assets": [completa(a) for a in data["assets"]]}
