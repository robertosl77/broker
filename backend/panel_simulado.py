"""Traduce el estado del intermediario simulado al formato que muestra el panel (decisión 73).

El panel ya sabe mostrar órdenes, lotes, saldo, reservado, resultados y gastos. Hasta ahora esos datos venían
del escenario escrito a mano; en una rueda simulada salen de las tablas del simulador y de las decisiones del
nivel 3 de cada corte. Importes en centavos. No inventa nada: lo que no ocurrió no aparece."""

import re

import sqlalchemy as sa

from . import costos, strategies
from .intermediario import simulado
from .simulation_inputs import APERTURA, precio_actual
from .store import (
    central_log,
    iol_links,
    sim_fills,
    sim_lots,
    sim_orders,
    sim_replacements,
)

LADO = {"COMPRA": "Compra", "VENTA": "Venta"}
MODALIDAD = {"INMEDIATA": "Inmediata", "PROGRAMADA": "Programada", simulado.AL_SUBIR: "Programada"}


def _hora_barra(bar):
    m = APERTURA + 5 * bar
    return f"{m // 60:02d}:{m % 60:02d}"


def _hora_ejecucion(f):
    """La de la barra o, si se cumplió minuto a minuto, ese minuto (decisión 261)."""
    return f["stamp"][11:16] or _hora_barra(f["bar"])


def _motivos(c, ids):
    ids = [i for i in ids if i]
    if not ids:
        return {}
    return {r.id: r for r in c.execute(sa.select(central_log.c.id, central_log.c.reason, central_log.c.technique).where(central_log.c.id.in_(ids)))}


def _con_titulos(proyeccion):
    """Decisión 100: el modelo cita noticias por id («n2»); en pantalla se ve el título de la noticia."""
    titulos = ((proyeccion.get("noticias") or {}).get("titulos")) or {}
    # una cita a un id que no está entre las noticias enviadas no le dice nada al usuario: se quita
    sin_ids = (re.sub(r"\s*\((n\d+)\)", lambda m: m.group(0) if m.group(1) in titulos else "", f)
               for f in proyeccion.get("fundamentos") or [])
    return [re.sub(r"\bn\d+\b", lambda m: "«" + titulos[m.group(0)] + "»" if m.group(0) in titulos else m.group(0), f)
            for f in sin_ids]


def _noticias(proyeccion):
    n = proyeccion.get("noticias")
    return None if not n else {"hechos": n.get("hechos"), "cobertura": n.get("cobertura"),
                               "version": n.get("version_grafo")}


def _tendencia(t):
    """Decisión 187: hacia dónde van las noticias de la empresa y cuál es la última."""
    if not t:
        return None
    u = t.get("ultima") or {}
    return {"estado": t["estado"], "titulo": u.get("titulo"), "fecha": u.get("fecha"), "sin_comprobar": bool(u.get("sin_comprobar"))}


def resumen_decisiones(decisiones):
    """Lo mínimo de cada decisión del nivel 3 para verla en el gráfico y en la evidencia del corte."""
    return [{"symbol": d["instrumento"], "intencion": d["intencion"], "estado": d["estado"], "accion": d["accion"],
             "autor": (d.get("estrategia") or {}).get("id"),  # decisión 269: puede ser el que compró el lote y no el vigente
             "motivo": d["motivo"], "tecnica": d.get("tecnica"), "limite": d.get("precio_limite"), "cantidad": d.get("cantidad_validada"),
             "veto": d["vetos"][0]["codigo"] if d.get("vetos") else None, "orden": d.get("orden_id"),
             "estimado": (d.get("proyeccion") or {}).get("objetivo"),
             **{k: (d.get("proyeccion") or {}).get(k) for k in ("direccion", "momento", "incertidumbre")},
             "fundamentos": _con_titulos(d.get("proyeccion") or {}),
             "noticias": _noticias(d.get("proyeccion") or {}),
             "tendencia": _tendencia(d.get("tendencia_noticias")),
             # decisión 92: qué propuso el nivel 3 y con qué números lo frenó Python, para verlo en el corte
             "salida": (d.get("proyeccion") or {}).get("salida_prevista"),
             "registro_id": d.get("registro_id"), "corte": d.get("corte"), "recorrido": (d.get("proyeccion") or {}).get("recorrido"),
             "interprete": (d.get("proyeccion") or {}).get("interprete_nombre"),
             "motivos": (d.get("proyeccion") or {}).get("motivos"),
             **({"rango_informativo": d["proyeccion"]["rango_informativo"]}
                if "rango_informativo" in (d.get("proyeccion") or {}) else {}),
             **({"elder_comparacion": {k: d["comparacion_elder"][k] for k in ("seleccionada", "referencia", "motivo")}}
                if d.get("comparacion_elder") else {}),
             "propuesta": _propuesta(d.get("propuesta_original")),
             **({"alcance": d["alcance_compra"]} if d.get("alcance_compra") else {}),
             "calculos": {k: (d.get("calculos") or {}).get(k) for k in
                          ("neto_esperado", "costo_compra", "costo_venta_previsto", "costo_venta", "delta_minimo")}}
            for d in decisiones]


def _propuesta(p):
    if not p or not p.get("evaluable") or p.get("accion") in (None, "ESPERAR"):
        return None
    return {"accion": p["accion"], "modalidad": p.get("modalidad"), "precio": p.get("precio"),
            "cantidad": p.get("cantidad"), "motivo": p.get("motivo")}


def completar_ejecuciones(c, run_id, stamp, data):
    """Cortes guardados antes de la decisión 104 no traen las ejecuciones de cada orden: se toman de la tabla de
    ejecuciones del simulador, solo hasta ese corte (lo que se sabía en ese momento)."""
    faltan = [o for o in data.get("orders") or [] if "fills" not in o]
    if not faltan or not stamp:
        return data
    lado = {v: k for k, v in LADO.items()}
    for o in faltan:
        orden = c.execute(sa.select(sim_orders.c.id).where(
            sim_orders.c.run_id == run_id, sim_orders.c.symbol == o["symbol"], sim_orders.c.side == lado.get(o["side"]),
            sim_orders.c.created_stamp.like("% " + o["at"])).order_by(sim_orders.c.id.desc())).scalar()
        ejec = [] if orden is None else c.execute(sa.select(sim_fills).where(
            sim_fills.c.order_id == orden, sim_fills.c.stamp <= stamp).order_by(sim_fills.c.id)).mappings().all()
        o["fills"] = [{"bar": f["bar"], "at": _hora_ejecucion(f), "price": f["price"], "qty": f["qty"]} for f in ejec]
    return data


def completar_estimados(c, account_id, stamp, data):
    """Cortes guardados antes de la decisión 83 no traen el valor estimado: se toma del registro del nivel 2
    en el log central (mismo corte, empresa e intención; el más reciente)."""
    faltan = [d for d in data.get("decisions") or [] if "estimado" not in d]
    if not faltan or not stamp:
        return data
    corte = stamp.replace(" ", "T")
    filas = c.execute(sa.select(central_log.c.symbol, central_log.c.detail).where(
        central_log.c.account_id == account_id, central_log.c.level == "2", central_log.c.kind == "RESULTADO",
        central_log.c.cut.like(corte + "%")).order_by(central_log.c.id)).all()
    ultimo = {}
    for simbolo, detalle in filas:
        detalle = detalle or {}
        principal = next((e for e in detalle.get("escenarios") or [] if e.get("principal")), None)
        if principal:
            ultimo[(simbolo, detalle.get("intencion"))] = principal
    for d in faltan:
        e = ultimo.get((d["symbol"], d["intencion"]))
        if e:
            d.update(estimado=e.get("objetivo_precio"), direccion=e.get("direccion"), momento=e.get("momento_objetivo"),
                     incertidumbre=e.get("incertidumbre"), fundamentos=(e.get("fundamentos") or [])[:3])
    return data


def vista(c, run_id, config, data, decisiones, dia=""):
    """Devuelve `data` (snapshot del corte) con cartera, órdenes y decisiones del simulador."""
    efectivo, reservado, disponible = simulado.saldo(c, run_id, config)
    ordenes = [dict(r) for r in c.execute(sa.select(sim_orders).where(sim_orders.c.run_id == run_id)
                                          .order_by(sim_orders.c.id)).mappings()]
    fills = [dict(r) for r in c.execute(sa.select(sim_fills).where(sim_fills.c.run_id == run_id)
                                        .order_by(sim_fills.c.id)).mappings()]
    lotes = [dict(r) for r in c.execute(sa.select(sim_lots).where(sim_lots.c.run_id == run_id)
                                        .order_by(sim_lots.c.id)).mappings()]
    # decisión 106: orden nueva → la que reemplazó (cancelación + orden por el remanente, mismo objetivo)
    reemplaza = dict(c.execute(sa.select(sim_replacements.c.order_id, sim_replacements.c.replaces_id)
                               .where(sim_replacements.c.run_id == run_id)).all())
    unidas = {}  # decisión 150: propuestas que el titular hizo a mano en IOL
    for e in c.execute(sa.select(iol_links).where(iol_links.c.run_id == run_id)).mappings():
        u = unidas.setdefault(e["order_id"], {"qty": 0, "left": 0, "price": e["price"], "at": e["stamp"][11:]})
        u["qty"], u["left"] = u["qty"] + e["qty"], u["left"] + e["qty"] - e["sold"]
    def a_mano(o):
        if o["side"] == "COMPRA":
            return {k: unidas[o["id"]][k] for k in ("qty", "price", "at")} if o["id"] in unidas else None
        return {"qty": o["qty"]} if unidas and o["decision_id"] is None else None
    motivos = _motivos(c, [o["decision_id"] for o in ordenes])
    autores = simulado.autores(c, [o["id"] for o in ordenes])
    por_orden = {}
    for f in fills:
        por_orden.setdefault(f["order_id"], []).append(f)
    # costo total de cada lote = compras ejecutadas de su orden (precio × cantidad + comisión)
    costo_lote = {}
    for lot in lotes:
        costo_lote[lot["id"]] = sum(f["price"] * f["qty"] + f["fee"] for f in por_orden.get(lot["order_id"], []))
    gastos = sum(f["fee"] for f in fills)
    ventas = {}
    for o in ordenes:
        if o["side"] == "VENTA":
            ventas.setdefault(o["lot_id"], []).append(o)
    realizado, neto_orden, realizado_simbolo = 0, {}, {}
    for lot in lotes:
        vendido = costo_lote[lot["id"]] - lot["cost_remaining"]  # costo de lo ya vendido
        cobrado = {o["id"]: sum(f["price"] * f["qty"] - f["fee"] for f in por_orden.get(o["id"], []))
                   for o in ventas.get(lot["id"], [])}
        total = sum(cobrado.values())
        neto_lote = total - vendido if total else 0
        realizado += neto_lote
        realizado_simbolo[lot["symbol"]] = realizado_simbolo.get(lot["symbol"], 0) + neto_lote
        unidades = {o["id"]: sum(f["qty"] for f in por_orden.get(o["id"], [])) for o in ventas.get(lot["id"], [])}
        vendidas = sum(unidades.values())
        for oid, monto in cobrado.items():
            if unidades[oid]:
                neto_orden[oid] = monto - round(vendido * unidades[oid] / vendidas)

    # número de lote por empresa: cada orden de compra origina un lote (C1, C2…); su venta lleva el mismo número
    numero, por_simbolo = {}, {}
    for o in ordenes:
        if o["side"] == "COMPRA":
            if o["id"] in reemplaza and reemplaza[o["id"]] in numero:  # mismo objetivo: conserva su número
                numero[o["id"]] = numero[reemplaza[o["id"]]]
                continue
            por_simbolo[o["symbol"]] = por_simbolo.get(o["symbol"], 0) + 1
            numero[o["id"]] = por_simbolo[o["symbol"]]
    ultimo = {a["symbol"]: precio_actual(a) for a in data["assets"] if a["prices"]}
    por_id = {lot["id"]: lot for lot in lotes}

    def previsto(o):
        """Decisión 245: lo que dejaría una venta que espera, con lo que ya vendió. Una inmediata no tiene precio propio: se usa el último."""
        lot, faltan = por_id.get(o["lot_id"]), o["qty"] - o["filled_qty"]
        precio = o["limit_price"] if o["kind"] != "INMEDIATA" else max(ultimo.get(o["symbol"]) or 0, o["limit_price"] or 0)
        if o["side"] != "VENTA" or o["state"] not in simulado.PENDIENTES or not lot or not precio or not 0 < faltan <= lot["qty_remaining"]:
            return None
        propio = {"costo": lot["cost_remaining"], "cantidad": lot["qty_remaining"], "abierto": lot["opened_stamp"]}
        return neto_orden.get(o["id"], 0) + costos.neto_venta(propio, faltan, precio, config, o["created_stamp"][:10])[0]

    hora_orden = {o["id"]: o["created_stamp"][11:16] for o in ordenes}
    orden_de_lote = {lot["id"]: lot["order_id"] for lot in lotes}
    filas = []
    for o in ordenes:
        ejec = por_orden.get(o["id"], [])
        filas.append({
            "orderId": o["id"], "symbol": o["symbol"], "day": o["created_stamp"][:10], "at": o["created_stamp"][11:16], "side": LADO[o["side"]],
            "kind": MODALIDAD.get(o["kind"], o["kind"]),
            "target": o["limit_price"] if o["limit_price"] is not None and o["kind"] != "INMEDIATA" else (ejec[0]["price"] if ejec else None),
            **({"rising": True} if o["kind"] == simulado.AL_SUBIR else {}),  # decisión 191: espera a que el precio suba hasta ahí
            "lot": f"L{o['lot_id']}" if o["lot_id"] else "—",  # id interno; el panel muestra el número del par
            "fill": _hora_ejecucion(ejec[-1]) if o["state"] == "EJECUTADA" and ejec else None,
            # decisión 104: dónde se ejecutó, para unir en el gráfico el envío con la ejecución
            # cada ejecución, también las parciales: barra, hora, precio y cantidad
            "fills": [{"bar": f["bar"], "at": _hora_ejecucion(f), "price": f["price"], "qty": f["qty"]} for f in ejec],
            "reason": getattr(motivos.get(o["decision_id"]), "reason", None) or ("La vendiste a mano en IOL." if a_mano(o) else "Sin motivo registrado."),
            **({"iol": a_mano(o)} if a_mano(o) else {}),
            "technique": getattr(motivos.get(o["decision_id"]), "technique", None),  # decisión 282
            "net": neto_orden.get(o["id"]),
            "expectedNet": previsto(o),
            "author": autores.get(o["id"]),
            **({"switched": True} if o["switched"] else {}),
            **({"cancelled": o["cancel_reason"]} if o["cancel_reason"] else {}),  # decisión 298
            "state": o["state"], "qty": o["qty"], "filled": o["filled_qty"],
            "replaces": hora_orden.get(reemplaza.get(o["id"])),  # hora de envío de la orden que reemplaza
            "pair": numero.get(o["id"]) if o["side"] == "COMPRA" else numero.get(orden_de_lote.get(o["lot_id"])),
        })
    abierto = 0
    assets = []
    for a in data["assets"]:
        held = [{"id": f"L{x['id']}", "cost": round(x["cost_remaining"] / x["qty_remaining"]), "qty": x["qty_remaining"],
                 "pair": numero.get(x["order_id"]), "day": x["opened_stamp"][:10], "price": por_orden[x["order_id"]][0]["price"],
                 **({"iol": True} if unidas.get(x["order_id"], {}).get("left") else {})}
                for x in lotes if x["symbol"] == a["symbol"] and x["qty_remaining"] > 0]
        abierto_simbolo = sum((ultimo.get(a["symbol"], 0) - x["cost"]) * x["qty"] for x in held)
        abierto += abierto_simbolo
        # resultado de la empresa: lo ya realizado (neto de costos) y lo abierto (antes de los costos de salida)
        # decisión 250: desde qué precio se gana vendiendo todo lo que hay, con las comisiones de ese día
        propios = [{"costo": x["cost_remaining"], "cantidad": x["qty_remaining"], "abierto": x["opened_stamp"],
                    "delta_unidad": strategies.delta_minimo(strategies.quien_cuida(autores.get(x["order_id"]), {})[0])}
                   for x in lotes if x["symbol"] == a["symbol"] and x["qty_remaining"] > 0]
        held = [{**h, **costos.franjas([p], config, dia)} for h, p in zip(held, propios, strict=True)]
        assets.append({**a, **costos.franjas(propios, config, dia), "lots": held, "realized": realizado_simbolo.get(a["symbol"], 0), "openResult": abierto_simbolo})
    from .nivel3.decisor import OSCILADOR_ELDER_TEMPORAL
    return {**data, "assets": assets, "orders": filas, "cash": efectivo, "reserved": reservado,
            "available": disponible, "realized": realizado, "openResult": abierto, "fees": gastos,
            "decisions": resumen_decisiones(decisiones), "source": "simulador",
            "initial": config["simulador.capital_inicial"],
            "graphConfig": {**{k: v for k, v in config.items() if k.startswith("tecnica.")},
                            "elder.oscilador": OSCILADOR_ELDER_TEMPORAL}}
