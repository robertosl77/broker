"""Barras de 10 minutos y de una hora de varias ruedas seguidas (decisión 191). Las usa Elder.

Cada empresa trae los precios de 5 minutos de la rueda en curso. Elder mira el gráfico de una hora y el de 10 minutos, y a la mañana no
alcanzan las barras de hoy: por eso cada empresa lleva además, en `previas`, las barras ya cerradas de las ruedas anteriores. Viajan
aparte de los demás datos para que ninguna otra estrategia cambie. Precios en centavos; cada barra es [cierre, mínimo, máximo].

Las barras se cuentan desde la apertura. La última hora de la rueda dura 30 minutos.

`alcance` mira las mismas ruedas para saber cuánto suele moverse el precio desde cada hora hasta el cierre (decisión 198)."""

from math import log, sqrt
from statistics import median

RUEDAS = 5  # las anteriores que se leen: 40 horas, de sobra para una media de 13
RUEDAS_ALCANCE, RUEDAS_ALCANCE_MINIMO = 10, 5  # las que se miran para saber cuánto suele moverse, y cuántas hacen falta (ESTIMADO)
GUARDADAS = 60  # barras de 10 minutos anteriores que se conservan
SALTO = 0.35  # si entre una rueda y la siguiente el precio cambia más que esto, cambió la escala (un split): lo anterior no sirve
POR_BARRA = {"10min": 2, "60min": 12}  # barras de 5 minutos que entran en cada una


def agrupar(precios, minimos, maximos, tamano, completa=False):
    """[[cierre, mínimo, máximo]] de las barras ya cerradas. `precios[0]` es la apertura y entra en la primera; una barra de 5 minutos
    sin dato va en None y no se inventa. `completa`: la rueda terminó, así que la última también cuenta aunque sea más corta."""
    salida, ultima = [], len(precios) - 1
    for desde in range(1, ultima + 1, tamano):
        hasta = desde + tamano - 1
        if hasta > ultima and not completa:
            break
        indices = range(0 if desde == 1 else desde, min(hasta, ultima) + 1)
        cierres = [precios[i] for i in indices if precios[i]]
        if cierres:
            bajos = [(minimos[i] if i < len(minimos) else None) or precios[i] for i in indices if precios[i]]
            altos = [(maximos[i] if i < len(maximos) else None) or precios[i] for i in indices if precios[i]]
            salida.append([cierres[-1], min(bajos), max(altos)])
    return salida


def del_autor(estrategia):
    """Los minutos de la barra más fina con que entra ese autor (`configuracion.frecuencias.barras_min`, decisión 262). None: usa las
    de siempre."""
    return (((estrategia or {}).get("configuracion") or {}).get("frecuencias") or {}).get("barras_min")


def finas(velas, tamano, minuto=None):
    """Las barras de hoy de `tamano` minutos ya cerradas, armadas con los precios de cada minuto. Vacío si no los hay: en Simulación, o
    si los precios llegan cada 5 minutos. `minuto`: hasta cuál, contado desde la apertura."""
    m = (velas or {}).get("minuto")
    if not m or not tamano:
        return []
    return agrupar(*(m[k][:None if minuto is None else minuto + 1] for k in ("precios", "minimos", "maximos")), tamano)


def previas(ruedas):
    """Lo que se conserva de las ruedas anteriores. `ruedas`: [(precios, mínimos, máximos)] de 5 minutos, de la más vieja a la última."""
    diez, horas, cierre = [], [], None
    for precios, minimos, maximos in ruedas:
        validos = [p for p in precios if p]
        if not validos:
            continue
        if cierre and abs(validos[0] / cierre - 1) > SALTO:
            diez, horas = [], []
        diez += agrupar(precios, minimos, maximos, POR_BARRA["10min"], True)
        horas += [b[0] for b in agrupar(precios, minimos, maximos, POR_BARRA["60min"], True)]
        cierre = validos[-1]
    return {"10min": diez[-GUARDADAS:], "60min": horas}


def dias_corridos(ruedas):
    """Cuántos días de calendario hacia atrás se buscan esas ruedas."""
    return 4 * ruedas


def alcance(ruedas, barra):
    """Cuánto se alejó el precio desde esa hora hasta el cierre en las ruedas anteriores, por raíz de barra (decisión 198). None si no
    hay al menos `RUEDAS_ALCANCE_MINIMO` con precio a esa hora.

    Es la mediana de lo que bajó y la de lo que subió, promediadas: medidas por separado repiten la tendencia de esos días y aciertan
    menos. Se divide por la raíz del tiempo porque no todas terminan a la misma hora (los días de Yahoo, a las 17:00)."""
    bajas, subas = [], []
    for precios, minimos, maximos in ruedas:
        ultimo = max((i for i, p in enumerate(precios) if p), default=0)
        if barra >= ultimo or not precios[barra]:
            continue
        resto = [i for i in range(barra + 1, ultimo + 1) if precios[i]]
        bajo, alto = min(minimos[i] or precios[i] for i in resto), max(maximos[i] or precios[i] for i in resto)
        raiz = sqrt(ultimo - barra)
        bajas.append(max(0, log(precios[barra] / bajo)) / raiz)
        subas.append(max(0, log(alto / precios[barra])) / raiz)
    return (median(bajas) + median(subas)) / 2 if len(bajas) >= RUEDAS_ALCANCE_MINIMO else None


def de_empresa(asset):
    """El bloque `velas` de los datos del nivel 1: las barras anteriores y, de hoy, los precios de 5 minutos con su mínimo y su máximo."""
    faltan = set(asset.get("missing") or ())
    precios = [None if i in faltan else p for i, p in enumerate(asset["prices"])]
    return {"previas": asset.get("previas") or {"10min": [], "60min": []}, "precios": precios,
            "minimos": asset.get("lows") or [], "maximos": asset.get("highs") or [],
            # decisión 262: los mismos precios, minuto a minuto; cada autor arma con ellos la barra que pide su libro
            **({"minuto": {"precios": m["prices"], "minimos": m["lows"], "maximos": m["highs"]}} if (m := asset.get("minutes")) else {}),
            # decisión 261: [[minuto desde la apertura, mínimo]] de después de la última barra cerrada; solo los mira el stop de Elder
            **({"recientes": asset["recent_lows"]} if asset.get("recent_lows") else {}),
            # La fuente es explícita. No inferir fiabilidad a partir de un volumen positivo.
            **({"fuente_volumen": asset["volume_source"], "volumenes": asset.get("volume") or []}
               if asset.get("volume_source") in ("SIMULADO", "VERIFICADO") else {})}


def barras(velas, marco):
    """Las barras cerradas de ese marco, de la más vieja a la última: [[cierre, mínimo, máximo]] (en 60 minutos, las anteriores traen
    solo el cierre)."""
    antes = velas["previas"].get(marco) or []
    hoy = agrupar(velas["precios"], velas["minimos"], velas["maximos"], POR_BARRA[marco])
    primero, ultimo = next((p for p in velas["precios"] if p), None), None
    if antes:
        ultimo = antes[-1] if marco == "60min" else antes[-1][0]
    if primero and ultimo and abs(primero / ultimo - 1) > SALTO:
        antes = []
    return [*([x, x, x] for x in antes), *hoy] if marco == "60min" else [*antes, *hoy]
