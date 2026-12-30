"""El stop de Elder, que solo sube (decisión 191; E:43, pág. 243, y E:48, págs. 266 a 268).

Al comprar va un escalón debajo del mínimo de la barra anterior o de la barra en que se compró, el más bajo. Esa barra es la del autor
(2 minutos, decisión 262) o, sin precios minuto a minuto, la de 5. Cuando la suba supera lo que
mide una barra en promedio, protege la mitad de lo ganado desde el precio de compra hasta el máximo; nunca queda por debajo de lo que
se pagó. Se recalcula en cada barra con lo que ya pasó, así que no hace falta guardar nada."""

from statistics import mean

from .. import velas
from ..nivel1.tecnicas.barra_previa import ESCALON
from ..simulation_inputs import APERTURA, barra_que_incluye, minutos


def _bajo_de_la_compra(bloque, minuto, barra_min):
    """El mínimo de la barra fina en que se compró, hasta donde se sabe. None sin precios minuto a minuto."""
    m = bloque.get("minuto")
    if not m or not barra_min:
        return None
    desde = max(0, minuto - 1) // barra_min * barra_min + 1
    return min((x for x in m["minimos"][0 if desde == 1 else desde:desde + barra_min] if x), default=None)


def vigente(lote, datos, corte, barras, hasta=None, barra_min=None):
    """El stop del lote con las barras de 5 minutos hasta `hasta` (sin él, todas). None si se compró sin stop."""
    stop, bloque = lote.get("stop"), (datos or {}).get("velas")
    if stop is None or not bloque or not lote.get("entrada"):
        return stop
    precios, minimos, maximos = (bloque[k][:hasta] for k in ("precios", "minimos", "maximos"))
    compra = barra_que_incluye(lote["abierto"]) if lote["abierto"][:10] == corte[:10] else -1
    if 0 <= compra < len(precios):
        bajo = (_bajo_de_la_compra(bloque, minutos(lote["abierto"]) - APERTURA, barra_min)
                or (minimos[compra] if compra < len(minimos) else None) or precios[compra])
        stop = min(stop, bajo - ESCALON) if bajo else stop
    despues = [x for i, p in enumerate(precios) if i > compra and p and (x := (maximos[i] if i < len(maximos) else None) or p)]
    antes = velas.barras({**bloque, "precios": precios[:compra + 1]}, "10min")[-barras:]
    if despues and antes and (suba := max(despues) - lote["entrada"]) > mean(b[2] - b[1] for b in antes):
        stop = max(stop, lote["entrada"] + suba // 2)
    return stop


def alcanzado(lote, datos, corte, barras, ultimo, barra_min=None):
    """El stop que el precio tocó, o None. En la última barra vale su mínimo contra el stop que había antes de ella: una orden de stop
    se cumple con solo tocarla, aunque después el precio se recupere."""
    bloque = (datos or {}).get("velas")
    if bloque and len(bloque["precios"]) > 1:
        i = len(bloque["precios"]) - 1
        antes = vigente(lote, datos, corte, barras, i, barra_min)
        bajo = bloque["minimos"][i] if i < len(bloque["minimos"]) else None
        if antes is not None and bajo and bajo <= antes and not (lote["abierto"][:10] == corte[:10] and barra_que_incluye(lote["abierto"]) >= i):
            return antes
    ahora = vigente(lote, datos, corte, barras, None, barra_min)
    if ahora is not None and bloque:  # decisión 261: lo tocado después de la última barra cerrada, si ya se había comprado
        desde = minutos(lote["abierto"]) - APERTURA if lote["abierto"][:10] == corte[:10] else -1
        if any(n > desde and bajo <= ahora for n, bajo in bloque.get("recientes") or ()):
            return ahora
    return ahora if ahora is not None and ultimo <= ahora else None
