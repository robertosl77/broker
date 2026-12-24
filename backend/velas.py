"""Barras de 10 minutos y de una hora de varias ruedas seguidas (decisión 191). Las usa Elder.

Cada empresa trae los precios de 5 minutos de la rueda en curso. Elder mira el gráfico de una hora y el de 10 minutos, y a la mañana no
alcanzan las barras de hoy: por eso cada empresa lleva además, en `previas`, las barras ya cerradas de las ruedas anteriores. Viajan
aparte de los demás datos para que ninguna otra estrategia cambie. Precios en centavos; cada barra es [cierre, mínimo, máximo].

Las barras se cuentan desde la apertura. La última hora de la rueda dura 30 minutos."""

RUEDAS = 5  # las anteriores que se leen: 40 horas, de sobra para una media de 13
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


def de_empresa(asset):
    """El bloque `velas` de los datos del nivel 1: las barras anteriores y, de hoy, los precios de 5 minutos con su mínimo y su máximo."""
    faltan = set(asset.get("missing") or ())
    precios = [None if i in faltan else p for i, p in enumerate(asset["prices"])]
    return {"previas": asset.get("previas") or {"10min": [], "60min": []}, "precios": precios,
            "minimos": asset.get("lows") or [], "maximos": asset.get("highs") or []}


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
