"""Force Index (E:42, pp. 227-234; E:43, p. 239).
Cambio de cierre por volumen de la barra, EMA2 para la onda, EMA13 de contexto.
Solo volumen por barra con procedencia explícita; nunca el acumulado IOL ni un
reparto estimado tras huecos. Por ahora solo el simulador declara volumen sintético.
"""

from ..contrato import Omitida
from ._divergencias_elder import divergencias, nueva
from ._velas import entero
from .medias_intradia import exponencial
from ...simulation_inputs import indice_barra

NOMBRE, VERSION, MARCOS = "indice_fuerza", "1", ("10min",)


def _barras(datos, corte):
    velas = (datos or {}).get("velas") or {}
    fuente = velas.get("fuente_volumen")
    if fuente not in ("SIMULADO", "VERIFICADO"):
        raise Omitida("El Índice de Fuerza necesita volumen por barra confiable; IOL/importaciones aún no están validados (#101).",
                      codigo="VOLUMEN_NO_CONFIABLE")
    precios, minimos, maximos, volumenes = (velas.get(k) or [] for k in ("precios", "minimos", "maximos", "volumenes"))
    # Solo tramo consecutivo de barras cerradas. La apertura es una cotización,
    # no una barra adicional; no se mezclarán acciones de la rueda anterior.
    salida = []
    for fin in range(2, min(len(precios) - 1, indice_barra(corte)) + 1, 2):
        indices = (fin - 1, fin)
        if any(i >= len(vec) or vec[i] is None for i in indices for vec in (precios, minimos, maximos, volumenes)):
            salida = []
            continue
        if any(not (0 < minimos[i] <= precios[i] <= maximos[i]) or
               isinstance(volumenes[i], bool) or not isinstance(volumenes[i], (int, float)) or volumenes[i] < 0
               for i in indices):
            salida = []
            continue
        salida.append([precios[fin], min(minimos[i] for i in indices), max(maximos[i] for i in indices),
                       sum(volumenes[i] for i in indices)])
    return salida, fuente


def calcular(parametros, datos, corte, marco):
    corta, larga = entero(parametros, "corta", 2), entero(parametros, "larga", 2)
    extremo, ventana = entero(parametros, "ventana_extremo", 2), entero(parametros, "ventana_divergencia")
    if corta >= larga:
        raise Omitida("La EMA corta debe ser menor que la larga.", codigo="PARAMETRO_INVALIDO")
    barras, fuente = _barras(datos, corte)
    requeridas = corta + extremo + 1
    cob = {"marco": marco, "requeridas": requeridas, "disponibles": len(barras), "desde": None, "hasta": None}
    if len(barras) < requeridas:
        raise Omitida(f"Hacen falta {requeridas} barras consecutivas con volumen fiable; hay {len(barras)}.", cob, "COBERTURA_INSUFICIENTE")
    if not any(b[3] > 0 for b in barras):
        raise Omitida("No hay volumen negociado en el tramo.", cob, "SIN_VOLUMEN")
    fuerza = [(b[0] - a[0]) * b[3] for a, b in zip(barras, barras[1:])]
    fi = exponencial(fuerza, corta)
    contexto = exponencial(fuerza, larga)
    valor, anterior = fi[-1], fi[-2]
    alineada = [None] * (len(barras) - len(fi)) + fi
    halladas = divergencias(barras, alineada, alineada, ventana)
    nuevo_minimo = valor < min(fi[-extremo - 1:-1])
    return {"valor": round(valor, 4), "anterior": round(anterior, 4),
            "ema_larga": round(contexto[-1], 4) if contexto else None, "fuente_volumen": fuente,
            "nuevo_minimo": nuevo_minimo, "retroceso": valor < 0 and not nuevo_minimo,
            "divergencias": halladas, "divergencia": nueva(halladas)}, cob
