"""Varias compras de una empresa vendidas juntas (decisión 284).

Al vender se comparan las alternativas: cada compra sola, algunas juntas o todas. Entre las que hoy no pierden, sumar otra nunca baja el
total, así que alcanza con mirar los grupos más grandes: si ellos no llegan a la ganancia mínima, ninguno más chico llega.
- Primero todas. Si alguna es de otro día, el total tiene que llegar a la ganancia mínima de lo que pasó de día.
- Si no llega, las compradas hoy entre sí y las de otros días entre sí, cada grupo con su mínimo.
- Ninguna que pierda entra, aunque otra la compense: eso queda para la compensación de pérdidas (decisión 276).
- Solo ventas inmediatas: una venta programada espera su precio y se cumple por su cuenta."""

from .. import costos
from . import controles


def elegir(pedidos, lotes, config, dia, delta_unidad=None):
    """De lo que el autor vendería ahora, [(pedido, datos de la venta junta)] con lo que llega a su ganancia mínima. Vacío si no hay."""
    por_id = {x["id"]: x for x in lotes}
    todas = [(p, x) for p in pedidos if p["modalidad"] == "INMEDIATA" and (x := por_id[p["lote"]])
             and costos.neto_venta(x, p["cantidad"], p["precio"], config, dia)[0] >= 0]
    de_hoy = [g for g in todas if costos.comprado_hoy(g[1], dia)]
    de_antes = [g for g in todas if g not in de_hoy]
    return _venta(todas, config, dia, delta_unidad) or [*_venta(de_hoy, config, dia, delta_unidad), *_venta(de_antes, config, dia, delta_unidad)]


def _venta(grupo, config, dia, delta_unidad):
    if len(grupo) < 2:
        return []
    minimo = costos.ganancia_minima(config, delta_unidad, sum(p["cantidad"] for p, _ in grupo), all(costos.comprado_hoy(x, dia) for _, x in grupo))
    neto = sum(controles.neto_completo(x, p["cantidad"], p["precio"], config, dia) for p, x in grupo)
    if neto < minimo:
        return []
    # si el precio baja antes de ejecutarse: juntas siguen llegando al mínimo y ninguna pasa a perder
    partes = [costos.con_lo_de_mas(x, p["cantidad"]) for p, x in grupo]
    propias = [{"cantidad": p["cantidad"], "costo": round(x["costo"] * p["cantidad"] / x["cantidad"]), "abierto": x.get("abierto")} for p, x in grupo]
    piso = max(costos.desde_que_gana(partes, config, dia, minimo), *(costos.desde_que_gana([x], config, dia) for x in propias))
    datos = {"lotes": [p["lote"] for p, _ in grupo], "neto": neto, "minimo": minimo, "piso": piso}
    return [(p, datos) for p, _ in grupo]
