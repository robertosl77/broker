"""Divergencias de Elder entre extremos de precio y del oscilador (E:30, 41, 42).

Adaptación explícita: pivotes locales confirmados con una ventana simétrica y comparación
en los dos últimos extremos de precio. Se exige giro del oscilador desde el segundo
extremo; la señal solo es nueva en la barra que confirma el pivote. No mira al futuro.
"""


def _pivotes(valores, ventana, signo):
    return [
        i for i in range(ventana, len(valores) - ventana)
        if valores[i] is not None and all(
            valores[j] is not None and signo * valores[i] > signo * valores[j]
            for j in range(i - ventana, i + ventana + 1) if j != i
        )
    ]


def divergencias(barras, bajos, altos, ventana, sobreventa=None, sobrecompra=None):
    """Series alineadas con barras; None antes del calentamiento. Pivotes de precio H/L, no cierres.

    En osciladores acotados se marca fuerte si el primer extremo estaba fuera de la
    zona normal y el segundo vuelve dentro. No se exige el cruce para toda divergencia.
    """
    halladas = []
    for signo, columna, valores, direccion, umbral in (
        (-1, 1, bajos, "ALCISTA", sobreventa), (1, 2, altos, "BAJISTA", sobrecompra)
    ):
        precio = [b[columna] for b in barras]
        pivotes = [i for i in _pivotes(precio, ventana, signo) if valores[i] is not None]
        if len(pivotes) < 2:
            continue
        i, j = pivotes[-2:]
        a, b = valores[i], valores[j]
        if i < 1 or j < 1 or len(valores) <= j + 1 or any(valores[k] is None for k in (i - 1, i + 1, j - 1, j + 1)):
            continue
        # La cotización marca un extremo más acusado, pero el oscilador pierde fuerza y gira.
        if not (signo * precio[j] > signo * precio[i] and signo * b < signo * a
                and signo * valores[i - 1] < signo * a and signo * valores[i + 1] < signo * a
                and signo * valores[j - 1] < signo * b and signo * valores[j + 1] < signo * b):
            continue
        confirmada = j + ventana
        halladas.append({
            "direccion": direccion, "precio_primero": precio[i], "precio_segundo": precio[j],
            "oscilador_primero": round(a, 4), "oscilador_segundo": round(b, 4),
            "fuerte": umbral is not None and signo * a > signo * umbral >= signo * b,
            "antiguedad_barras": len(barras) - 1 - confirmada,
        })
    return sorted(halladas, key=lambda d: d["antiguedad_barras"])


def nueva(halladas):
    """Solo un giro recién confirmado; no reactivar una señal vieja en cada corte."""
    return next((d for d in halladas if d["antiguedad_barras"] == 0), None)
