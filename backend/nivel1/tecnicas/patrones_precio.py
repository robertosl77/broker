"""Patrones de precio de cambio de tendencia (Murphy, M:5-6): doble techo, doble piso y hombro-cabeza-hombro
(normal e invertido).

Usa los máximos y mínimos confirmados de la técnica de tendencia (su `ventana`) y la tolerancia de soportes y
resistencias (`tolerancia_pct`) para decidir cuándo dos precios son «casi iguales». No tiene parámetros propios.
Un patrón está CONFIRMADO cuando algún cierre posterior a su último punto cruza el cuello; si no, está FORMANDO.
Un patrón cuyo precio ya superó el extremo que lo define (por ejemplo, un nuevo máximo por encima de un doble
techo) queda anulado y no se informa. Objetivo (regla PR1 de Murphy): la altura del patrón proyectada desde el
cuello en el punto de la ruptura, y ahí queda fijo (antes de la ruptura es provisorio y sigue al cuello); se informa si el precio ya lo alcanzó después de la ruptura.
"""

from ..contrato import Omitida, cobertura, serie
from .tendencia import pivotes

NOMBRE, VERSION, MARCOS = "patrones_precio", "1", ("1D", "5min")
COMPARTIDOS = {"ventana": ("tendencia", "ventana"), "tolerancia_pct": ("soporte_resistencia", "tolerancia_pct")}


def alternados(cierres, ventana):
    """Máximos (H) y mínimos (L) en orden; dos seguidos del mismo tipo se quedan con el más extremo."""
    altos, bajos = pivotes(cierres, ventana)
    puntos = sorted([(i, "H") for i in altos] + [(i, "L") for i in bajos])
    out = []
    for i, tipo in puntos:
        if out and out[-1][1] == tipo:
            previo = out[-1][0]
            mejor = cierres[i] > cierres[previo] if tipo == "H" else cierres[i] < cierres[previo]
            if mejor:
                out[-1] = (i, tipo)
            continue
        out.append((i, tipo))
    return out


def _parecidos(a, b, tolerancia):
    return abs(a - b) <= (a + b) / 2 * tolerancia / 100


def _cuello(p0, p1, en):
    (i0, v0), (i1, v1) = p0, p1
    return v1 if i1 == i0 else v0 + (v1 - v0) * (en - i0) / (i1 - i0)


def buscar(cierres, ventana, tolerancia):
    """Patrones vigentes, del más viejo al más reciente. Cada uno con índices de sus puntos."""
    seq = alternados(cierres, ventana)
    ultimo = len(cierres) - 1
    hallados = []
    for k in range(len(seq)):
        # hombro-cabeza-hombro: H L H L H (o invertido: L H L H L)
        if k + 4 < len(seq):
            idx = [seq[k + j][0] for j in range(5)]
            tipo0 = seq[k][1]
            s1, _, cab, _, s2 = (cierres[i] for i in idx)
            signo = 1 if tipo0 == "H" else -1
            if signo * cab > signo * s1 and signo * cab > signo * s2 and _parecidos(s1, s2, tolerancia):
                hallados.append(("HCH" if signo == 1 else "HCH_INVERTIDO", idx, signo))
        # doble techo / doble piso: H L H (o L H L)
        if k + 2 < len(seq):
            idx = [seq[k + j][0] for j in range(3)]
            a, medio, b = (cierres[i] for i in idx)
            signo = 1 if seq[k][1] == "H" else -1
            if _parecidos(a, b, tolerancia) and signo * medio < signo * min(a, b, key=lambda x: signo * x):
                hallados.append(("DOBLE_TECHO" if signo == 1 else "DOBLE_PISO", idx, signo))
    # un doble techo o piso armado con puntos de un hombro-cabeza-hombro es parte de ese patrón, no otro
    hch = [set(idx) for tipo, idx, _ in hallados if tipo.startswith("HCH")]
    hallados = [h for h in hallados if h[0].startswith("HCH") or not any(set(h[1]) <= g for g in hch)]
    hallados.sort(key=lambda h: (h[1][-1], len(h[1])))
    salida = []
    for tipo, idx, signo in hallados:
        extremos = [cierres[i] for i in idx[::2]]
        tope = max(extremos) if signo == 1 else min(extremos)
        despues = cierres[idx[-1] + 1:]
        # anulado si después del último punto el precio superó el extremo del patrón
        if any(signo * c > signo * tope * (1 + signo * tolerancia / 100) for c in despues):
            continue
        cuellos = [(i, cierres[i]) for i in idx[1::2]]
        pico = idx[len(idx) // 2] if tipo.startswith("HCH") else idx[0]
        if len(cuellos) == 1:
            cuellos = cuellos * 2
        cuello_pico = _cuello(cuellos[0], cuellos[-1], pico)
        altura = abs(cierres[pico] - cuello_pico) if tipo.startswith("HCH") else abs(sum(extremos) / 2 - cuellos[0][1])
        cuello_hoy = _cuello(cuellos[0], cuellos[-1], ultimo)
        roto = [j for j in range(idx[-1] + 1, ultimo + 1)
                if signo * cierres[j] < signo * _cuello(cuellos[0], cuellos[-1], j)]
        objetivo = (_cuello(cuellos[0], cuellos[-1], roto[0]) if roto else cuello_hoy) - signo * altura
        alcanzado = bool(roto) and any(signo * cierres[j] <= signo * objetivo for j in range(roto[0], ultimo + 1))
        salida.append({
            "tipo": tipo, "indices": idx, "objetivo_alcanzado": alcanzado, "direccion": "BAJISTA" if signo == 1 else "ALCISTA",
            "estado": "CONFIRMADO" if roto else "FORMANDO", "ruptura": roto[0] if roto else None,
            "cuello_inicio": cuellos[0], "cuello": cuello_hoy, "altura": altura,
            "objetivo": objetivo,
        })
    return salida


def calcular(parametros, datos, corte, marco):
    parametros = parametros or {}
    ventana, tolerancia = parametros.get("ventana"), parametros.get("tolerancia_pct")
    if (not isinstance(ventana, int) or isinstance(ventana, bool) or ventana < 1
            or not isinstance(tolerancia, (int, float)) or isinstance(tolerancia, bool) or not 0 < tolerancia <= 100):
        raise Omitida("Faltan 'ventana' (de la técnica de tendencia) o 'tolerancia_pct' (de soportes y resistencias).",
                      codigo="PARAMETRO_AUSENTE")
    barras = serie(datos, marco, corte)
    minimo = 2 * ventana + 3
    cob = cobertura(marco, minimo, barras)
    if len(barras) < minimo:
        raise Omitida(f"Hacen falta al menos {minimo} barras y hay {len(barras)}.", cob, "COBERTURA_INSUFICIENTE")
    cierres = [b["c"] for b in barras]
    patrones = []
    for p in buscar(cierres, ventana, tolerancia):
        patrones.append({
            "tipo": p["tipo"],
            "direccion": p["direccion"],
            "estado": p["estado"],
            "puntos": [{"t": barras[i]["t"], "c": cierres[i]} for i in p["indices"]],
            "ruptura": barras[p["ruptura"]]["t"] if p["ruptura"] is not None else None,
            "cuello": {"valor": round(p["cuello"])},
            "altura": {"valor": round(p["altura"])},
            "objetivo": {"valor": round(p["objetivo"])},
            "objetivo_alcanzado": p["objetivo_alcanzado"],
        })
    return {"patrones": patrones, "activo": patrones[-1] if patrones else None, "hasta": barras[-1]["t"]}, cob
