"""Lo común a las técnicas de Murphy en su plazo (decisión 285): las ruedas ya cerradas con su mínimo y su máximo, y los picos y valles."""

from ..contrato import Omitida, serie


def entero(parametros, nombre, minimo=1):
    x = (parametros or {}).get(nombre)
    if not isinstance(x, int) or isinstance(x, bool) or x < minimo:
        raise Omitida(f"Falta '{nombre}' ({minimo} o más).", codigo="PARAMETRO_AUSENTE")
    return x


def ruedas(datos, marco, corte):
    """[(día, mínimo, máximo, cierre)] hasta ayer. De una rueda sin mínimo y máximo conocidos se usa el cierre."""
    extremos = (datos or {}).get("extremos") or {}
    return [(b["t"][:10], *(extremos.get(b["t"]) or (b["c"], b["c"])), b["c"]) for b in serie(datos, marco, corte)]


def extremos_locales(valores, lados, elegir):
    """[(posición, posición en que se confirmó)]: el menor (`elegir` = min) o el mayor (max) entre las `lados` barras de cada lado."""
    return [(j, j + lados) for j in range(lados, len(valores) - lados) if valores[j] == elegir(valores[j - lados:j + lados + 1])]
