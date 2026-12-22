"""Lo que hay en IOL, convertido en lotes (I-027, I-028, I-035 D; decisiones 108 y 135).

Recorre las operaciones ejecutadas en orden y arma un lote por cada compra. Una venta se descuenta del lote en peor
circunstancia entre los que no pierden (el de menor ganancia); si todos pierden, del que menos pierde, y si empatan, del más
antiguo. Al final compara con la tenencia que informa IOL:
- si IOL tiene más, la diferencia es una posición anterior al período consultado: un lote con el costo promedio de IOL;
- si IOL tiene menos, no se adivina: la empresa queda SIN_CONCILIAR y Broker no opina sobre ella.
Es una cuenta que se rehace entera cada vez: leer dos veces lo mismo da lo mismo. Las comisiones son estimadas, porque el
listado de IOL no las trae. Importes en centavos."""

from ..scenario import ASSETS
from .mercado import _centavos, momento

COMPRAS, VENTAS = ("compra", "purchase", "buy"), ("venta", "sale", "sell")
CONOCIDAS = {s: k for s, _, k, _ in ASSETS}


def _tipo(titulo):
    """Acción o CEDEAR; None para bonos, fondos y lo demás. IOL no publica la lista exacta de nombres de tipo."""
    t = str(titulo.get("type") or "").strip().lower()
    return "CEDEAR" if t.startswith("cedear") else "Acción" if t.startswith(("acci", "stock", "equit")) else CONOCIDAS.get(str(titulo.get("symbol") or "").upper())


def _lado(tipo):
    t = str(tipo or "").strip().lower()
    return "COMPRA" if t.startswith(COMPRAS) else "VENTA" if t.startswith(VENTAS) else None


def ejecuciones(operaciones):
    """Compras y ventas en pesos con algo ejecutado, sin repetir y en orden."""
    salida = {}
    for o in operaciones:
        hecho, cuando = o.get("executed") or {}, momento(o.get("execution_date")) or momento(o.get("order_date"))
        lado, cantidad, precio = _lado(o.get("type")), hecho.get("qty"), _centavos(hecho.get("price"))
        if not lado or not cantidad or cantidad <= 0 or cantidad != int(cantidad) or not precio or not cuando or o.get("currency") != "ARS":
            continue
        # el número de la orden identifica la operación: pedirla otra vez no la duplica
        salida[str(o.get("order_id"))] = {"id": str(o.get("order_id")), "symbol": str(o.get("symbol") or "").upper(), "lado": lado,
                                          "cantidad": int(cantidad), "precio": precio, "stamp": cuando.strftime("%Y-%m-%d %H:%M")}
    return sorted(salida.values(), key=lambda e: (e["stamp"], e["id"]))


def _elegir(lotes, neto_unidad):
    """El lote del que sale una venta manual (regla de I-027 e I-028)."""
    def ganancia(x):
        unidad = x["costo"] / x["cantidad"]
        return (neto_unidad - unidad) / unidad
    sin_perdida = [x for x in lotes if ganancia(x) >= 0]
    if sin_perdida:
        return min(sin_perdida, key=lambda x: (ganancia(x), x["abierto"]))
    return min(lotes, key=lambda x: (-ganancia(x), x["abierto"]))


def lotes_de(ejecutadas, config):
    """{símbolo: lotes abiertos} según las operaciones."""
    compra, venta = (config.get(k) or 0 for k in ("nivel3.comision_compra_pct", "nivel3.comision_venta_pct"))
    abiertos = {}
    for e in ejecutadas:
        propios = abiertos.setdefault(e["symbol"], [])
        if e["lado"] == "COMPRA":
            propios.append({"id": "IOL-" + e["id"], "cantidad": e["cantidad"], "costo": round(e["precio"] * e["cantidad"] * (1 + compra / 100)),
                            "abierto": e["stamp"], "origen": "MANUAL"})
            continue
        quedan = e["cantidad"]
        while quedan and propios:  # lo que exceda es de una posición anterior al período: se ve al comparar con la tenencia
            lote = _elegir(propios, e["precio"] * (1 - venta / 100))
            n = min(quedan, lote["cantidad"])
            lote["costo"] -= round(lote["costo"] * n / lote["cantidad"])
            lote["cantidad"] -= n
            quedan -= n
            if not lote["cantidad"]:
                propios.remove(lote)
    return abiertos


def conciliar(operaciones, posiciones, config):
    """{"positions": [...]} de acciones y CEDEARs en pesos, con sus lotes."""
    por_empresa, salida = lotes_de(ejecuciones(operaciones), config), []
    for p in posiciones:
        titulo, cantidad = p.get("instrument") or {}, p.get("quantity")
        tipo, simbolo = _tipo(titulo), str(titulo.get("symbol") or "").upper()
        if not tipo or not simbolo or titulo.get("currency") != "ARS" or not cantidad or cantidad <= 0:
            continue
        lotes = [dict(x) for x in por_empresa.get(simbolo, [])]
        cuenta = sum(x["cantidad"] for x in lotes)
        fila = {"symbol": simbolo, "name": str(titulo.get("name") or simbolo)[:60], "kind": tipo, "qty": cantidad, "state": "OK", "lots": lotes}
        costo = _centavos((p.get("cost_basis") or {}).get("average_entry_price"))
        if cantidad != int(cantidad) or cuenta > cantidad:
            fila.update(state="SIN_CONCILIAR", lots=[], detail=f"IOL informa {cantidad:g} y las operaciones dan {cuenta}.")
        elif cuenta < cantidad:
            if costo:
                n = int(cantidad) - cuenta
                lotes.insert(0, {"id": f"IOL-PREVIO-{simbolo}", "cantidad": n, "costo": costo * n, "abierto": "", "origen": "PREVIO"})
            else:
                fila.update(state="SIN_CONCILIAR", lots=[], detail="IOL no informa a qué precio se compró.")
        salida.append(fila)
    return {"positions": sorted(salida, key=lambda f: f["symbol"])}
