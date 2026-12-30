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
PESOS = {"ARS", "AR$", "$", "PESO", "PESOS", "PESO ARGENTINO", "PESO_ARGENTINO", "PESOS ARGENTINOS"}  # IOL documenta ARS; lo demás, por si cambia
ESTADOS = {"completed": "Ejecutada", "finished": "Ejecutada", "pending": "Pendiente", "cancelled": "Cancelada", "canceled": "Cancelada", "rejected": "Rechazada"}
A_LA_VISTA = 50  # operaciones que se guardan para mostrar, de la más nueva a la más vieja
CONOCIDAS = {s: k for s, _, k, _ in ASSETS}


def _tipo(titulo):
    """Acción o CEDEAR; None para bonos, fondos y lo demás. IOL no publica la lista exacta de nombres de tipo."""
    t = str(titulo.get("type") or "").strip().lower()
    return "CEDEAR" if t.startswith("cedear") else "Acción" if t.startswith(("acci", "stock", "equit")) else CONOCIDAS.get(str(titulo.get("symbol") or "").upper())


def _en_pesos(moneda):
    return str(moneda or "").strip().upper() in PESOS


def _lado(tipo):
    t = str(tipo or "").strip().lower()
    return "COMPRA" if t.startswith(COMPRAS) else "VENTA" if t.startswith(VENTAS) else None


def ejecuciones(operaciones):
    """Compras y ventas en pesos con algo ejecutado, sin repetir y en orden."""
    salida = {}
    for o in operaciones:
        hecho, cuando = o.get("executed") or {}, momento(o.get("execution_date")) or momento(o.get("order_date"))
        lado, cantidad, precio = _lado(o.get("type")), hecho.get("qty"), _centavos(hecho.get("price"))
        if not lado or not cantidad or cantidad <= 0 or cantidad != int(cantidad) or not precio or not cuando or not _en_pesos(o.get("currency")):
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
                            "abierto": e["stamp"], "precio": e["precio"], "origen": "MANUAL"})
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
        if not tipo or not simbolo or not _en_pesos(titulo.get("currency")) or not cantidad or cantidad <= 0:
            continue
        lotes = [dict(x) for x in por_empresa.get(simbolo, [])]
        cuenta = sum(x["cantidad"] for x in lotes)
        fila = {"symbol": simbolo, "name": str(titulo.get("name") or simbolo)[:60], "kind": tipo, "qty": cantidad, "state": "OK", "lots": lotes,
                "price": _centavos((p.get("market_value") or {}).get("current_price"))}
        costo = _centavos((p.get("cost_basis") or {}).get("average_entry_price"))
        if cantidad != int(cantidad) or cuenta > cantidad:
            fila.update(state="SIN_CONCILIAR", lots=[], detail=f"IOL informa {cantidad:g} y las operaciones dan {cuenta}.")
        elif cuenta < cantidad:
            if costo:
                n = int(cantidad) - cuenta
                lotes.insert(0, {"id": f"IOL-PREVIO-{simbolo}", "cantidad": n, "costo": costo * n, "abierto": "", "precio": costo, "origen": "PREVIO"})
            else:
                fila.update(state="SIN_CONCILIAR", lots=[], detail="IOL no informa a qué precio se compró.")
        salida.append(fila)
    return {"positions": sorted(salida, key=lambda f: f["symbol"])}


def _saldo(ars):
    """(disponible hoy, disponible en 24 horas) en centavos; None lo que IOL no informe. Puede ser cero o negativo."""
    disponible = ars.get("available") if isinstance(ars.get("available"), dict) else {}
    return tuple(round(x * 100) if isinstance(x, (int, float)) and not isinstance(x, bool) else None for x in (disponible.get("t0"), disponible.get("t1")))


def cuenta(operaciones, posiciones, ars):
    """Lo que se muestra de la cuenta de IOL (decisión 145): saldo, valor de las acciones y compras y ventas. Lo que no se pudo leer
    o Broker no sigue se cuenta en `aside`, para que nada desaparezca sin aviso."""
    vistas, aparte = [], {}

    def dejar(motivo):
        aparte[motivo] = aparte.get(motivo, 0) + 1
    for o in operaciones:
        lado, cuando = _lado(o.get("type")), momento(o.get("execution_date")) or momento(o.get("order_date"))
        if not lado or not cuando:
            dejar(f"movimientos «{str(o.get('type') or 'sin tipo')[:30]}»" if not lado else "operaciones sin fecha")
            continue
        hecho, pedido = (o.get(k) if isinstance(o.get(k), dict) else {} for k in ("executed", "order"))
        estado = str(o.get("status") or "").strip().lower()
        vistas.append({"id": str(o.get("order_id")), "stamp": cuando.strftime("%Y-%m-%d %H:%M"), "symbol": str(o.get("symbol") or "").upper(),
                       "side": "Compra" if lado == "COMPRA" else "Venta", "qty": hecho.get("qty") or pedido.get("qty"), "done": bool(hecho.get("qty")),
                       "price": _centavos(hecho.get("price")) or _centavos(pedido.get("price")),
                       "state": ESTADOS.get(estado, str(o.get("status") or "")[:20]), "currency": "ARS" if _en_pesos(o.get("currency")) else str(o.get("currency") or "?")[:12]})
    valor = 0
    for p in posiciones:
        titulo, cantidad = p.get("instrument") or {}, p.get("quantity") or 0
        if cantidad <= 0:
            continue
        if not _tipo(titulo) or not _en_pesos(titulo.get("currency")):
            dejar(f"tenencias «{str(titulo.get('type') or 'sin tipo')[:30]}» en {str(titulo.get('currency') or '?')[:12]}")
            continue
        precio = _centavos((p.get("market_value") or {}).get("current_price"))
        valor = None if valor is None or precio is None else valor + round(precio * cantidad)
    hoy, manana = _saldo(ars or {})
    vistas.sort(key=lambda v: (v["stamp"], v["id"]), reverse=True)
    return {"cash": hoy, "cash_t1": manana, "value": valor, "operations": vistas[:A_LA_VISTA], "aside": aparte}
