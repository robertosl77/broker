"""Reconoce que la bolsa cerró antes de hora (decisión 194).

IOL no informa el horario del día. Lo que se ve es que dejan de llegar operaciones: la cotización por minuto sigue contestando, pero el
volumen acumulado del día ya no crece en ninguna empresa. Se mira solo lo guardado hasta el corte y no queda nada anotado: si vuelven las
operaciones, el corte siguiente lo ve y Broker sigue.

Para no confundir una pausa o una falla con un cierre, el silencio cuenta solo si Broker estuvo mirando todo ese tiempo (sin huecos por
internet, IOL o la PC) y si alcanza a varias empresas que ese mismo día venían operando seguido."""

from itertools import pairwise

from .. import settings
from ..simulation_inputs import APERTURA, CIERRE, minutos

CLAVE = "nivel4.cierre_sin_operaciones_min"
EMPRESAS = 5  # ESTIMADO: las que tienen que haber operado seguido y callarse juntas
SEGUIDO = 0.5  # ESTIMADO: en qué parte de las barras de 5 minutos anteriores hubo operaciones
BARRAS = 6  # ESTIMADO: media hora mirada antes del silencio, para saber si esa empresa operaba seguido
HUECO = 180  # segundos sin cotización desde los que no se sabe si hubo operaciones


def _operaba_seguido(filas):
    """Si hubo operaciones en buena parte de las barras de 5 minutos que Broker llegó a mirar."""
    por_barra = {f["second"] // 300: f["volume"] for f in filas}
    cambios = [despues > antes for antes, despues in pairwise(v for _, v in sorted(por_barra.items()))]
    return len(cambios) >= BARRAS and sum(cambios) >= SEGUIDO * len(cambios)


def _ultima_operacion(filas):
    """El segundo de la cotización que mostró la última operación."""
    return next((b["second"] for b, a in pairwise(reversed(filas)) if b["volume"] > a["volume"] or b.get("path")), filas[0]["second"])


def _tramos(filas):
    """[(desde, hasta)] en que Broker recibió cotizaciones sin huecos."""
    tramos = []
    for f in filas:
        if tramos and f["second"] - tramos[-1][1] <= HUECO:
            tramos[-1][1] = f["second"]
        else:
            tramos.append([f["second"], f["second"]])
    return tramos


def sin_operaciones_desde(empresas, hasta, espera):
    """El segundo de la última operación si la bolsa parece cerrada, o None. `empresas`: las cotizaciones de hoy de cada una, en orden y
    ninguna posterior a `hasta`; `espera`: segundos de silencio.

    Reconocido el cierre, un corte de internet o reabrir Broker no lo deshacen: solo una operación nueva."""
    empresas = [filas for filas in empresas if filas]
    ultima = max(map(_ultima_operacion, empresas), default=hasta)
    if hasta - ultima < espera:
        return None
    seguidas = [_tramos(filas) for filas in empresas if _operaba_seguido([f for f in filas if f["second"] <= ultima])]
    for t in range(hasta, ultima + espera - 1, -300):  # en este corte o en alguno anterior, desde que nadie opera
        if sum(any(a <= t - espera and b >= t - HUECO for a, b in tramos) for tramos in seguidas) >= EMPRESAS:
            return ultima
    return None


def marcar(c, data, empresas, stamp, hasta):
    """Agrega `closed_early` (la hora de la última operación) y el aviso a los datos del corte, si la bolsa cerró antes."""
    if not APERTURA <= minutos(stamp) < CIERRE:
        return data
    ultima = sin_operaciones_desde(empresas, hasta, settings.get(c, CLAVE) * 60)
    if ultima is not None:
        data["closed_early"] = f"{ultima // 3600:02d}:{ultima % 3600 // 60:02d}"
        data["alerts"].append(texto(data["closed_early"]))
    return data


def texto(hora):
    return f"Parece que la bolsa cerró antes: nadie opera desde las {hora}. Lo pendiente venció. Si vuelven a operar, Broker sigue solo."
