"""Soportes y resistencias (Murphy, M:4): precios donde la acción dejó de bajar o de subir varias veces.

Usa los máximos y mínimos confirmados de la técnica de tendencia (misma regla y misma `ventana`, que se toma
de esa técnica). Los que quedan a menos de `tolerancia_pct` entre sí forman un mismo nivel; un nivel cuenta si
tiene al menos `toques` puntos. Un máximo y un mínimo pueden formar el mismo nivel: un soporte roto pasa a ser
resistencia y al revés. Informa el soporte más cercano por debajo del último precio y la resistencia más
cercana por encima. Parámetros sin valores por defecto: ventana, tolerancia_pct, toques.

`un_toque` (opcional, propuesta 192): suma aparte, en `sueltos`, los máximos y mínimos confirmados que quedaron con menos toques. Solo
en 1D. No cambia `niveles`, `soporte` ni `resistencia`.

`cambio_de_rol` (opcional, propuesta 193): cada nivel dice su papel (`rol`). Nace como techo si su primer toque fue un máximo y como piso
si fue un mínimo, y lo cambia recién cuando un cierre lo pasa por más de `tolerancia_pct`.
"""

from ..contrato import Omitida, cobertura, serie
from .tendencia import pivotes, rol

NOMBRE, VERSION, MARCOS = "soporte_resistencia", "1", ("1D", "5min")
COMPARTIDOS = {"ventana": ("tendencia", "ventana")}  # decisión 115: la ventana se toma de la técnica de tendencia


def niveles(cierres, ventana, tolerancia_pct, toques, con_rol=False):
    """Niveles con sus toques, de menor a mayor precio. Cada punto es (índice, precio)."""
    altos, bajos = pivotes(cierres, ventana)
    puntos = sorted(((i, cierres[i]) for i in altos + bajos), key=lambda p: p[1])
    grupos = []
    for p in puntos:
        if grupos:
            g = grupos[-1]
            media = sum(x[1] for x in g) / len(g)
            if abs(p[1] - media) <= media * tolerancia_pct / 100:
                g.append(p)
                continue
        grupos.append([p])
    salida = []
    for g in grupos:
        if len(g) < toques:
            continue
        valor, primero = sum(x[1] for x in g) / len(g), min(x[0] for x in g)
        nivel = {"valor": round(valor), "toques": len(g), "ultimo_toque": max(x[0] for x in g)}
        if con_rol:
            nace = "RESISTENCIA" if primero in altos else "SOPORTE"
            nivel["rol"] = rol(cierres, lambda _, v=valor: v, primero, nace, tolerancia_pct / 100)
        salida.append(nivel)
    return salida


def calcular(parametros, datos, corte, marco):
    parametros = parametros or {}
    ventana, tolerancia, toques = (parametros.get(k) for k in ("ventana", "tolerancia_pct", "toques"))
    if (not isinstance(ventana, int) or isinstance(ventana, bool) or ventana < 1
            or not isinstance(toques, int) or isinstance(toques, bool) or toques < 2
            or not isinstance(tolerancia, (int, float)) or isinstance(tolerancia, bool) or not 0 < tolerancia <= 100):
        raise Omitida("Faltan 'ventana' (de la técnica de tendencia), 'tolerancia_pct' o 'toques' (entero ≥ 2).",
                      codigo="PARAMETRO_AUSENTE")
    barras = serie(datos, marco, corte)
    minimo = 2 * ventana + toques
    cob = cobertura(marco, minimo, barras)
    if len(barras) < minimo:
        raise Omitida(f"Hacen falta al menos {minimo} barras y hay {len(barras)}.", cob, "COBERTURA_INSUFICIENTE")
    precio = ((datos or {}).get("ultimo") or {}).get("precio")
    if precio is None:
        raise Omitida("No hay último valor de la acción.", cob, "ULTIMO_AUSENTE")
    cierres, con_rol = [b["c"] for b in barras], parametros.get("cambio_de_rol") is True
    lista = [{**n, "ultimo_toque": barras[n["ultimo_toque"]]["t"]}
             for n in niveles(cierres, ventana, tolerancia, toques, con_rol)]

    def cercano(nivel):
        if nivel is None:
            return None
        return {**nivel, "distancia_pct": round(100 * (nivel["valor"] / precio - 1), 2)}

    debajo = [n for n in lista if n["valor"] < precio]
    encima = [n for n in lista if n["valor"] > precio]
    sueltos = {}
    if parametros.get("un_toque") is True and marco == "1D":
        todos = niveles(cierres, ventana, tolerancia, 1, con_rol)
        sueltos = {"sueltos": [{**n, "ultimo_toque": barras[n["ultimo_toque"]]["t"]} for n in todos if n["toques"] < toques]}
    return {
        "ultimo": precio,
        "niveles": lista,
        "soporte": cercano(debajo[-1] if debajo else None),
        "resistencia": cercano(encima[0] if encima else None),
        "hasta": barras[-1]["t"],
        **sueltos,
    }, cob
