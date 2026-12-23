"""Patrones de precio de cambio de tendencia (Murphy, M:5-6): doble techo, doble piso y hombro-cabeza-hombro
(normal e invertido).

Usa los máximos y mínimos confirmados de la técnica de tendencia (su `ventana`) y la tolerancia de soportes y
resistencias (`tolerancia_pct`) para decidir cuándo dos precios son «casi iguales». Un patrón más bajo que esa
tolerancia no se informa: sus propios picos se confunden con el cuello.

Estados (decisión 164):
  FORMANDO    ningún cierre cruzó el cuello.
  RUPTURA     un cierre lo cruzó, pero todavía no de forma decisiva.
  CONFIRMADO  lo cruzó por `ruptura_pct` o, solo en días, con `cierres` seguidos del otro lado.
  SUSPENDIDO  estaba confirmado y un cierre volvió a pasar el cuello. Si lo pierde de nuevo, vuelve a CONFIRMADO.
  FALLIDO     lo recuperó con el mismo filtro que lo confirmó. Es definitivo.
Si el precio llega al objetivo antes de fallar, el patrón ya cumplió: queda CONFIRMADO con `objetivo_alcanzado`.
Un patrón cuyo precio ya superó el extremo que lo define (por ejemplo, un nuevo máximo por encima de un doble
techo) queda anulado y no se informa.

Además del estado se mira la `tendencia_previa` (SI, NO, NO_MEDIBLE) y el `volumen` de la ruptura (CONFIRMA, NO_CONFIRMA,
SIN_DATOS). Un patrón es `apto` si está CONFIRMADO, había una tendencia que revertir y, en los alcistas, la ruptura vino
con volumen. Lo que no se puede medir se informa y no lo descarta. Solo un patrón apto tiene `objetivo` (regla PR1: la altura
proyectada desde el cuello en el punto de la ruptura confirmada, y ahí queda fijo); `motivos` dice qué le falta a los demás.
"""

from ..contrato import Omitida, cobertura, serie
from .tendencia import pivotes

NOMBRE, VERSION, MARCOS = "patrones_precio", "2", ("1D", "5min")
COMPARTIDOS = {"ventana": ("tendencia", "ventana"), "tolerancia_pct": ("soporte_resistencia", "tolerancia_pct"),
               "dias": ("confirmacion_volumen", "dias"), "barras": ("confirmacion_volumen", "barras")}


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


def _seguir(cierres, desde, cuello, altura, signo, ruptura_pct, seguidos):
    """Recorre los cierres posteriores al último punto. (estado, ruptura, confirmación, objetivo, alcanzado).

    `seguidos`: cierres consecutivos que también dan por bueno un cruce; None si en ese marco no vale."""
    estado, ruptura, confirmacion, objetivo, cuenta = "FORMANDO", None, None, None, 0
    for j in range(desde, len(cierres)):
        n = cuello(j)
        lado = signo * (n - cierres[j])  # positivo: del lado hacia donde apunta el patrón
        decisivo = abs(lado) >= n * ruptura_pct / 100
        if estado in ("FORMANDO", "RUPTURA"):
            if lado <= 0:
                estado, ruptura, cuenta = "FORMANDO", None, 0
                continue
            if ruptura is None:
                ruptura = j
            cuenta += 1
            estado = "RUPTURA"
            if decisivo or (seguidos and cuenta >= seguidos):
                estado, confirmacion, cuenta = "CONFIRMADO", j, 0
                objetivo = cuello(ruptura) - signo * altura
        elif lado < 0:
            cuenta += 1
            if decisivo or (seguidos and cuenta >= seguidos):
                return "FALLIDO", ruptura, confirmacion, objetivo, False
            estado = "SUSPENDIDO"
        elif lado > 0:
            estado, cuenta = "CONFIRMADO", 0
        if confirmacion is not None and signo * cierres[j] <= signo * objetivo:
            return "CONFIRMADO", ruptura, confirmacion, objetivo, True
    return estado, ruptura, confirmacion, objetivo, False


def _tendencia_previa(cierres, seq, k, signo):
    """Si el patrón que empieza en seq[k] tenía algo que revertir: su primer pico superó al anterior y el mínimo de antes también
    fue más alto que el previo (en un piso, al revés)."""
    if k < 3:
        return "NO_MEDIBLE"
    pico, valle, pico_previo, valle_previo = (cierres[seq[k - n][0]] for n in range(4))
    return "SI" if signo * pico > signo * pico_previo and signo * valle > signo * valle_previo else "NO"


def _volumen(volumenes, ruptura, confirmacion, n):
    """Si alguna barra, desde la ruptura hasta la confirmación, operó más que el promedio de las `n` anteriores a la ruptura."""
    previas = volumenes[max(0, ruptura - n):ruptura]
    tramo = volumenes[ruptura:confirmacion + 1]
    if len(previas) < n or any(v is None for v in previas + tramo) or sum(previas) <= 0:
        return "SIN_DATOS"
    return "CONFIRMA" if max(tramo) > sum(previas) / n else "NO_CONFIRMA"


def _motivos(p):
    """Por qué un patrón no sirve para proyectar un precio. Vacío = apto."""
    out = {"FORMANDO": ["todavía no cruzó el cuello"], "RUPTURA": ["cruzó el cuello, pero no de forma decisiva"],
           "SUSPENDIDO": ["el precio volvió a pasar el cuello"], "FALLIDO": ["el precio recuperó el cuello"]}.get(p["estado"], [])
    if p["tendencia_previa"] == "NO":
        out = out + ["no había una tendencia previa que revertir"]
    if p["direccion"] == "ALCISTA" and p["volumen"] == "NO_CONFIRMA":
        out = out + ["la ruptura no vino con más volumen"]
    return out


def elegir(patrones):
    """El que manda: el apto más reciente que no llegó a su objetivo; si no hay, el más reciente que no haya fallado."""
    vigentes = [p for p in patrones if p["apto"] and not p["objetivo_alcanzado"]]
    otros = [p for p in patrones if p["estado"] != "FALLIDO"]
    return vigentes[-1] if vigentes else otros[-1] if otros else None


def buscar(cierres, ventana, tolerancia, ruptura_pct, seguidos=None, volumenes=None, n_volumen=None):
    """Patrones, del más viejo al más reciente. Cada uno con índices de sus puntos."""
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
                hallados.append(("HCH" if signo == 1 else "HCH_INVERTIDO", idx, signo, k))
        # doble techo / doble piso: H L H (o L H L)
        if k + 2 < len(seq):
            idx = [seq[k + j][0] for j in range(3)]
            a, medio, b = (cierres[i] for i in idx)
            signo = 1 if seq[k][1] == "H" else -1
            if _parecidos(a, b, tolerancia) and signo * medio < signo * min(a, b, key=lambda x: signo * x):
                hallados.append(("DOBLE_TECHO" if signo == 1 else "DOBLE_PISO", idx, signo, k))
    # un doble techo o piso armado con puntos de un hombro-cabeza-hombro es parte de ese patrón, no otro
    hch = [set(idx) for tipo, idx, _, _ in hallados if tipo.startswith("HCH")]
    hallados = [h for h in hallados if h[0].startswith("HCH") or not any(set(h[1]) <= g for g in hch)]
    hallados.sort(key=lambda h: (h[1][-1], len(h[1])))
    salida = []
    for tipo, idx, signo, k in hallados:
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
        if altura <= cuello_pico * tolerancia / 100:
            continue

        def cuello(j, extremos=(cuellos[0], cuellos[-1])):
            return _cuello(*extremos, j)
        estado, ruptura, confirmacion, objetivo, alcanzado = _seguir(cierres, idx[-1] + 1, cuello, altura, signo, ruptura_pct, seguidos)
        p = {"tipo": tipo, "indices": idx, "direccion": "BAJISTA" if signo == 1 else "ALCISTA", "estado": estado,
             "ruptura": ruptura, "confirmacion": confirmacion, "tendencia_previa": _tendencia_previa(cierres, seq, k, signo),
             "volumen": _volumen(volumenes, ruptura, confirmacion, n_volumen) if confirmacion is not None and volumenes and n_volumen
             else "SIN_DATOS" if confirmacion is not None else None,
             "cuello_inicio": cuellos[0], "cuello": cuello(ultimo), "altura": altura, "objetivo_alcanzado": alcanzado}
        p["motivos"] = _motivos(p)
        p["apto"] = not p["motivos"]
        p["objetivo"] = objetivo if p["apto"] else None
        salida.append(p)
    return salida


def _porcentaje(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool) and 0 < x <= 100


def _entero(x, minimo):
    return isinstance(x, int) and not isinstance(x, bool) and x >= minimo


def calcular(parametros, datos, corte, marco):
    parametros = parametros or {}
    ventana, tolerancia, ruptura_pct, seguidos = (parametros.get(k) for k in ("ventana", "tolerancia_pct", "ruptura_pct", "cierres"))
    if not _entero(ventana, 1) or not _porcentaje(tolerancia) or not _porcentaje(ruptura_pct) or not _entero(seguidos, 2):
        raise Omitida("Faltan 'ventana' (de la técnica de tendencia), 'tolerancia_pct' (de soportes y resistencias), 'ruptura_pct' o "
                      "'cierres' (entero ≥ 2).", codigo="PARAMETRO_AUSENTE")
    barras = serie(datos, marco, corte)
    minimo = 2 * ventana + 3
    cob = cobertura(marco, minimo, barras)
    if len(barras) < minimo:
        raise Omitida(f"Hacen falta al menos {minimo} barras y hay {len(barras)}.", cob, "COBERTURA_INSUFICIENTE")
    cierres = [b["c"] for b in barras]
    n_volumen = parametros.get("dias" if marco == "1D" else "barras")
    hallados = buscar(cierres, ventana, tolerancia, ruptura_pct, seguidos if marco == "1D" else None,
                      [b.get("v") for b in barras], n_volumen if _entero(n_volumen, 1) else None)

    def hora(i):
        return barras[i]["t"] if i is not None else None

    def informar(p):
        return {
            "tipo": p["tipo"],
            "direccion": p["direccion"],
            "estado": p["estado"],
            "apto": p["apto"],
            "motivos": p["motivos"],
            "puntos": [{"t": hora(i), "c": cierres[i]} for i in p["indices"]],
            "ruptura": hora(p["ruptura"]),
            "confirmacion": hora(p["confirmacion"]),
            "tendencia_previa": p["tendencia_previa"],
            "volumen": p["volumen"],
            "cuello": {"valor": round(p["cuello"])},
            "altura": {"valor": round(p["altura"])},
            "objetivo": {"valor": round(p["objetivo"])} if p["objetivo"] is not None else None,
            "objetivo_alcanzado": p["objetivo_alcanzado"],
        }
    activo = elegir(hallados)
    return {"patrones": [informar(p) for p in hallados], "activo": informar(activo) if activo else None, "hasta": barras[-1]["t"]}, cob
