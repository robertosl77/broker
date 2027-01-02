"""Cada cuánto analiza Broker (decisión 185): un solo lugar para la hora de los cortes, en Real, en Simulación y en las comparaciones.

Los cortes se cuentan desde la apertura; el del cierre se hace siempre, aunque no caiga justo."""

from math import ceil

import sqlalchemy as sa

from . import settings, strategies
from .simulation_inputs import APERTURA, CIERRE
from .store import account_settings

CLAVE = "nivel4.frecuencia_cortes_min"
PRECIOS = 1  # decisión 266: base de un minuto para todos los autores. Con cada precio se miran órdenes y stops; no se elige
# segundos por empresa de cada motor (niveles 2 y 3). Ollama y express: PC del titular, granite4.2:8b (decisión 155). Gemini: 25 s
# las 5 empresas, solo compras (decisión 88). Mecánico: medio segundo las 20 (decisión 148)
SEGUNDOS_POR_EMPRESA = {"mecanico": 0.025, "ollama_express": 13, "gemini": 5, "ollama": 153}


def del_autor(estrategia):
    """Las frecuencias que trae la ficha del autor (decisiones 261 y 265): {"decidir_min", "barras_min", …}, o None si no fija ninguna."""
    f = ((estrategia or {}).get("configuracion") or {}).get("frecuencias") or {}
    return f if f.get("decidir_min") else None


def con_autor(config, estrategia):
    """Los mismos parámetros con la frecuencia del autor en lugar de la general, si la trae."""
    f = del_autor(estrategia)
    return {**config, CLAVE: f["decidir_min"]} if f else config


def de(c, account=None, estrategia=None, real=False):
    """Los parámetros con que se calculan los relojes de esa cuenta: los del autor elegido y, si el titular lo cambió a mano después de
    elegirlo, el suyo (decisión 265). Sin `account`, solo los del autor."""
    autor = estrategia and (strategies.label(estrategia)[0], str(del_autor(estrategia)))
    return settings.recordado(c, ("ritmo", account, autor, real), lambda: _de(c, account, estrategia, real))


def _de(c, account, estrategia, real):
    # decisión 285: lo puesto a mano es de la estrategia que rige en Real; una que es solo para simular va siempre con la suya
    propia = strategies.active(c, account, real=True)
    estrategia = estrategia or (propia if real else strategies.active(c, account))
    config = con_autor(settings.values(c), estrategia)
    if account is None or strategies.label(estrategia)[0] != strategies.label(propia)[0]:
        return config
    t = account_settings.c
    return {**config, **dict(c.execute(sa.select(t.key, t.value).where(t.account_id == account, t.key.in_(settings.DE_LA_ESTRATEGIA))).all())}


def _al_reloj(minutos):
    """Nunca más rápido que los precios (decisión 261). Desde 5 minutos, siempre en la grilla de las barras."""
    return max(PRECIOS, ceil(minutos)) if minutos <= 2 else 5 * ceil(minutos / 5)


def efectiva(config):
    """Cada cuánto se decide, en Real. Cota conservadora con 25 % de holgura, basada en las estimaciones disponibles.
    Se usa el máximo configurado de empresas para que añadir una no sature la aplicación.
    """
    empresas = config.get("iol.empresas_maximo") or 20
    segundos = empresas * sum(SEGUNDOS_POR_EMPRESA.get(m, 0) for m in _motores(config))
    return _al_reloj(max(config.get(CLAVE) or 5, segundos / (60 * .75)))


def simulada(config, precios=5):
    """Cada cuánto se decide con precios que vienen de a `precios` minutos: simulaciones, comparaciones y repaso de cierre. Los inventados
    y los de los días más viejos vienen cada 5; los de un día real, con el detalle que tenga (decisión 268)."""
    return max(precios, efectiva(config))


def motivo(config):
    """Por qué no se decide a la frecuencia pedida, o None si se cumple."""
    return None if efectiva(config) == (config.get(CLAVE) or 5) else "El motor elegido necesita ese tiempo para la cantidad máxima de empresas."


def texto(minutos):
    return "1 minuto" if minutos == 1 else f"{minutos} minutos"


def cada(c, account, estrategia=None):
    """Minutos efectivos entre ciclos decisorios en Real; no controla el resumen visual."""
    return efectiva(de(c, account, estrategia, real=True))


def cada_simulada(c, account, estrategia=None, precios=5):
    return simulada(de(c, account, estrategia), precios)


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
    return empresas * max((SEGUNDOS_POR_EMPRESA.get(m, 0) for m in _motores(config)), default=0) > (config.get(CLAVE) or 5) * 60


def publico(config):
    """Lo que usa el dibujo de «Cada cuánto analiza Broker» en Parámetros."""
    return {"engines": _motores(config), "engineSeconds": SEGUNDOS_POR_EMPRESA}
