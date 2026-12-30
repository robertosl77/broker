"""Cada cuánto analiza Broker (decisión 185): un solo lugar para la hora de los cortes, en Real, en Simulación y en las comparaciones.

Los cortes se cuentan desde la apertura; el del cierre se hace siempre, aunque no caiga justo."""

from math import ceil

import sqlalchemy as sa

from . import settings, strategies
from .simulation_inputs import APERTURA, CIERRE
from .store import account_settings

CLAVE = "nivel4.frecuencia_cortes_min"
CLAVE_ORDENES = "nivel4.frecuencia_ordenes_min"
# segundos por empresa de cada motor (niveles 2 y 3). Ollama y express: PC del titular, granite4.2:8b (decisión 155). Gemini: 25 s
# las 5 empresas, solo compras (decisión 88). Mecánico: medio segundo las 20 (decisión 148)
SEGUNDOS_POR_EMPRESA = {"mecanico": 0.025, "ollama_express": 13, "gemini": 5, "ollama": 153}


def del_autor(estrategia):
    """Las frecuencias que trae la ficha del autor (decisiones 261 y 265): {"decidir_min", "cumplir_min", …}, o None si no fija ninguna."""
    f = ((estrategia or {}).get("configuracion") or {}).get("frecuencias") or {}
    return f if f.get("decidir_min") else None


def con_autor(config, estrategia):
    """Los mismos parámetros con las frecuencias del autor en lugar de las generales, si las trae."""
    f = del_autor(estrategia)
    return {**config, CLAVE: f["decidir_min"], CLAVE_ORDENES: f.get("cumplir_min") or f["decidir_min"]} if f else config


def de(c, account=None, estrategia=None):
    """Los parámetros con que se calculan los relojes de esa cuenta: los del autor elegido y, si el titular los cambió a mano después de
    elegirlo, los suyos (decisión 265). Sin `account`, solo los del autor."""
    config = con_autor(settings.values(c), estrategia or strategies.active(c, account))
    if account is None or estrategia and strategies.label(estrategia)[0] != strategies.label(strategies.active(c, account))[0]:
        return config
    t = account_settings.c
    return {**config, **dict(c.execute(sa.select(t.key, t.value).where(t.account_id == account, t.key.in_(settings.DE_LA_ESTRATEGIA))).all())}


def datos(config):
    """Cada cuántos minutos llega un precio. En línea cuenta 1: es el respaldo por minuto."""
    modo = config.get("nivel4.frecuencia_datos_iol") or "online"
    return 1 if modo == "online" else int(modo)


def _al_reloj(minutos, config):
    """Ninguna capa va más rápido que los precios (decisión 261). Desde 5 minutos, siempre en la grilla de las barras."""
    minutos = max(minutos, datos(config))
    if minutos <= 2:
        return ceil(minutos)
    unidad = max(5, datos(config))
    return unidad * ceil(minutos / unidad)


def efectiva(config):
    """Cada cuánto se decide, en Real. Cota conservadora con 25 % de holgura, basada en las estimaciones disponibles.
    Se usa el máximo configurado de empresas para que añadir una no sature la aplicación.
    """
    empresas = config.get("iol.empresas_maximo") or 20
    segundos = empresas * sum(SEGUNDOS_POR_EMPRESA.get(m, 0) for m in _motores(config))
    return _al_reloj(max(config.get(CLAVE) or 5, segundos / (60 * .75)), config)


def ordenes(config):
    """Cada cuánto se cumplen órdenes y stops, en Real. Cada corte también los mira: nunca es más lento que decidir."""
    return min(_al_reloj(config.get(CLAVE_ORDENES) or 5, config), efectiva(config))


def fina(config):
    """Si alguna de las dos capas necesita los precios minuto a minuto y no solo las barras de 5."""
    return min(ordenes(config), efectiva(config)) < 5


def simulada(config):
    """Cada cuánto se decide con precios que vienen de a 5 minutos: simulaciones, comparaciones y repaso de cierre."""
    return max(5, efectiva(config))


def motivo(config, clave):
    """Por qué una capa no va a la frecuencia pedida, o None si va."""
    pedida, real = config.get(clave) or 5, (efectiva if clave == CLAVE else ordenes)(config)
    if real == pedida:
        return None
    if real < pedida:
        return f"Cada decisión también cumple órdenes, y se decide cada {texto(real)}."
    if datos(config) > pedida:
        return f"Los precios llegan cada {texto(datos(config))}: ninguna capa puede ir más rápido."
    return "El motor elegido necesita ese tiempo para la cantidad máxima de empresas."


def texto(minutos):
    return "1 minuto" if minutos == 1 else f"{minutos} minutos"


def cada(c, account, estrategia=None):
    """Minutos efectivos entre ciclos decisorios en Real; no controla el resumen visual."""
    return efectiva(de(c, account, estrategia))


def cada_simulada(c, account, estrategia=None):
    return simulada(de(c, account, estrategia))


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
