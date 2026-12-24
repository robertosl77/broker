"""Cada cuánto analiza Broker (decisión 185): un solo lugar para la hora de los cortes, en Real, en Simulación y en las comparaciones.

Los cortes se cuentan desde la apertura; el del cierre se hace siempre, aunque no caiga justo."""

from . import settings
from .simulation_inputs import APERTURA, CIERRE

CLAVE = "nivel4.frecuencia_cortes_min"
# segundos por empresa de cada motor (niveles 2 y 3). Ollama y express: PC del titular, granite4.2:8b (decisión 155). Gemini: 25 s
# las 5 empresas, solo compras (decisión 88). Mecánico: medio segundo las 20 (decisión 148)
SEGUNDOS_POR_EMPRESA = {"mecanico": 0.025, "ollama_express": 13, "gemini": 5, "ollama": 153}


def cada(c):
    """Minutos entre cortes."""
    return settings.get(c, CLAVE)


def corte(minuto, frecuencia):
    """El corte vigente en ese minuto del día."""
    return CIERRE if minuto >= CIERRE else APERTURA + (minuto - APERTURA) // frecuencia * frecuencia


def siguiente(minuto, frecuencia):
    return min(corte(minuto, frecuencia) + frecuencia, CIERRE)


def cortes(frecuencia):
    """Los de una rueda, en minutos del día, sin el del cierre."""
    return range(APERTURA, CIERRE, frecuencia)


def _motores(config):
    return sorted({config[k] for k in ("nivel2.interprete", "nivel3.proponente") if config.get(k)})


def no_alcanza(config, empresas):
    """Si el motor elegido tarda, con esa cantidad de empresas, más que lo que hay entre dos cortes."""
    return empresas * max((SEGUNDOS_POR_EMPRESA.get(m, 0) for m in _motores(config)), default=0) > (config.get(CLAVE) or 10) * 60


def publico(config):
    """Lo que usa el dibujo de «Cada cuánto analiza Broker» en Parámetros."""
    return {"engines": _motores(config), "engineSeconds": SEGUNDOS_POR_EMPRESA}
