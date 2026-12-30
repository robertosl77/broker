"""Tendencia por máximos y mínimos (Murphy, M:4).

Alcista: los últimos máximos y los últimos mínimos van subiendo. Bajista: los dos van bajando.
Lateral: cualquier otro caso. La línea de tendencia une los mínimos en una alcista y los máximos en una
bajista (en lateral se informan los dos bordes). Parámetros (sin valores por defecto):
  ventana: un cierre es máximo (mínimo) si es el más alto (bajo) de las `ventana` barras de cada lado.
  cantidad: cuántos máximos y cuántos mínimos confirmados se comparan.
1D usa días cerrados; 1W y 1M agrupan esos mismos días por semana y por mes (cierre del último día), con varios años si los hay;
5min usa las barras hasta el corte. Un punto solo cuenta si ya tiene `ventana` barras después: nada se
confirma con información posterior al corte.
Tendencia rota (`rota`): el último cierre perdió el último mínimo de una alcista (o superó el último máximo de una bajista), o
cruzó la línea de tendencia si esa línea es válida, es decir si tiene al menos tres toques (M:4). En los dos casos, por más de
`tolerancia_pct` (se toma de soportes y resistencias; sin ella, cualquier cruce). Hace falta mirarlo aparte porque un máximo o un
mínimo nuevo recién se confirma `ventana` barras después.
`cambio_de_rol` (opcional, decisión 242): cada línea dice su papel (`rol`): la de los máximos es techo y la de los mínimos es piso hasta que
un cierre las pasa por más de `tolerancia_pct`.
"""

from datetime import date
from itertools import pairwise

from ..contrato import Omitida, cobertura, serie, serie_larga

NOMBRE, VERSION, MARCOS = "tendencia", "1", ("1D", "1W", "1M", "5min")
COMPARTIDOS = {"tolerancia_pct": ("soporte_resistencia", "tolerancia_pct")}


def agrupar(barras, marco):
    """Cierre del último día de cada semana ISO o de cada mes."""
    if marco == "1D" or marco == "5min":
        return barras
    grupos = {}
    for b in barras:
        d = date.fromisoformat(b["t"][:10])
        clave = d.isocalendar()[:2] if marco == "1W" else (d.year, d.month)
        grupos[clave] = b
    return list(grupos.values())


def pivotes(cierres, ventana):
    """Índices de máximos y de mínimos confirmados. En un empate cuenta el primero."""
    altos, bajos = [], []
    for i in range(ventana, len(cierres) - ventana):
        izq, der = cierres[i - ventana:i], cierres[i + 1:i + 1 + ventana]
        if cierres[i] > max(izq) and cierres[i] >= max(der):
            altos.append(i)
        if cierres[i] < min(izq) and cierres[i] <= min(der):
            bajos.append(i)
    return altos, bajos


def sentido(valores):
    if all(b > a for a, b in pairwise(valores)):
        return "SUBEN"
    if all(b < a for a, b in pairwise(valores)):
        return "BAJAN"
    return "MIXTOS"


def linea(puntos, hasta):
    """Recta por el primer y el último punto, prolongada hasta la última barra."""
    (i0, v0), (i1, v1) = puntos[0], puntos[-1]
    pendiente = (v1 - v0) / (i1 - i0) if i1 != i0 else 0
    return round(v1 + pendiente * (hasta - i1))


def rol(cierres, nivel, desde, nace, margen):
    """SOPORTE o RESISTENCIA (decisión 242). Un nivel nace como lo que fue y solo cambia de papel si un cierre posterior lo pasa por
    más de `margen` (Murphy, cap. 4: «penetrated by a significant margin»). `nivel(i)`: su valor en la barra i."""
    papel = nace
    for i in range(desde + 1, len(cierres)):
        if cierres[i] > nivel(i) * (1 + margen):
            papel = "SOPORTE"
        elif cierres[i] < nivel(i) * (1 - margen):
            papel = "RESISTENCIA"
    return papel


def rota(cierres, puntos, cantidad, signo, margen):
    """`puntos`: todos los mínimos de una alcista (signo 1) o los máximos de una bajista (signo -1)."""
    def perdio(nivel):
        return signo * cierres[-1] < signo * nivel * (1 - signo * margen)
    if perdio(cierres[puntos[-1]]):
        return True
    usados = [(i, cierres[i]) for i in puntos[-cantidad:]]
    toques = sum(abs(cierres[i] - linea(usados, i)) <= cierres[i] * margen for i in puntos)
    return toques >= 3 and perdio(linea(usados, len(cierres) - 1))


def calcular(parametros, datos, corte, marco):
    parametros = parametros or {}
    ventana, cantidad = parametros.get("ventana"), parametros.get("cantidad")
    if not all(isinstance(x, int) and not isinstance(x, bool) for x in (ventana, cantidad)) or ventana < 1 or cantidad < 2:
        raise Omitida("Faltan 'ventana' (entero ≥ 1) o 'cantidad' (entero ≥ 2).", codigo="PARAMETRO_AUSENTE")
    base = serie_larga(datos, corte) if marco in ("1W", "1M") else serie(datos, marco, corte)
    barras = agrupar(base, marco)
    minimo = 2 * ventana + 1 + 2 * (cantidad - 1)
    cob = cobertura(marco, minimo, barras)
    cierres = [b["c"] for b in barras]
    altos, bajos = pivotes(cierres, ventana)
    if len(altos) < cantidad or len(bajos) < cantidad:
        raise Omitida(
            f"Hacen falta {cantidad} máximos y {cantidad} mínimos confirmados y hay {len(altos)} y {len(bajos)}.",
            cob, "COBERTURA_INSUFICIENTE")
    todos = {"ALCISTA": bajos, "BAJISTA": altos}
    altos, bajos = altos[-cantidad:], bajos[-cantidad:]
    s_altos, s_bajos = sentido([cierres[i] for i in altos]), sentido([cierres[i] for i in bajos])
    tendencia = ("ALCISTA" if s_altos == s_bajos == "SUBEN" else
                 "BAJISTA" if s_altos == s_bajos == "BAJAN" else "LATERAL")
    ultimo = len(cierres) - 1
    resultado = {
        "tendencia": tendencia,
        "maximos_sentido": s_altos,
        "minimos_sentido": s_bajos,
        "maximos": [{"t": barras[i]["t"], "c": cierres[i]} for i in altos],
        "minimos": [{"t": barras[i]["t"], "c": cierres[i]} for i in bajos],
        "soporte": {"valor": linea([(i, cierres[i]) for i in bajos], ultimo)},
        "resistencia": {"valor": linea([(i, cierres[i]) for i in altos], ultimo)},
        "ultimo_cierre": {"valor": cierres[-1]},
        "hasta": barras[-1]["t"],
    }
    if parametros.get("cambio_de_rol") is True:  # decisión 242
        margen = (parametros.get("tolerancia_pct") or 0) / 100
        for clave, indices, nace in (("soporte", bajos, "SOPORTE"), ("resistencia", altos, "RESISTENCIA")):
            puntos = [(i, cierres[i]) for i in indices]
            resultado[clave]["rol"] = rol(cierres, lambda i, puntos=puntos: linea(puntos, i), indices[-1], nace, margen)
    if tendencia == "ALCISTA":
        resultado["linea_tendencia"] = "soporte"
    elif tendencia == "BAJISTA":
        resultado["linea_tendencia"] = "resistencia"
    else:
        resultado["linea_tendencia"] = None
    resultado["rota"] = tendencia != "LATERAL" and rota(
        cierres, todos[tendencia], cantidad, 1 if tendencia == "ALCISTA" else -1, (parametros.get("tolerancia_pct") or 0) / 100)
    return resultado, cob
