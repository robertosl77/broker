"""Evidencia original del log por corrida; consultas exclusivamente de lectura.

Los snapshots y el log detallado se compactan. Esta proyección conserva lo
necesario para explicar una decisión, sin guardar de nuevo series de mercado
ni reinterpretar señales. Las comparaciones recalculadas no son lo ocurrido.
Importes en centavos, salvo porcentajes explícitos.
"""
from collections import Counter, defaultdict
from datetime import date
from math import ceil, isfinite

import sqlalchemy as sa

from . import jornadas_vista
from .store import central_log, elder_muestras, sim_audit, sim_fills, sim_orders


def _stamp(corte):
    return corte[:10] + " " + corte[11:16]


def configuracion(config):
    """Solo parámetros bursátiles; nunca tokens, credenciales o datos de IOL."""
    return {k: v for k, v in (config or {}).items()
            if k.startswith(("tecnica.", "elder.", "nivel2.", "nivel3.", "simulador."))
            and not any(p in k.lower() for p in ("clave", "key", "token", "secret", "password"))}


def _tecnicas(proyeccion):
    originales = proyeccion.get("_evidencia_original")
    if originales is None:
        return None
    return [{k: t.get(k) for k in ("tecnica", "version", "marco", "parametros", "estado",
                                  "motivo", "codigo", "cobertura", "resultado")} for t in originales]


def _equilibrio(d):
    """Referencia aritmética neta con costos originales del control de compra.
    No es una señal de Elder ni un veto. Nada se calcula si faltan los datos.
    """
    if d.get("intencion") != "COMPRA":
        return None
    k, config = d.get("calculos") or {}, d.get("parametros") or {}
    monto, costo, qty = k.get("monto"), k.get("costo_compra"), d.get("cantidad_validada")
    pct = config.get("nivel3.comision_venta_pct")
    if not all(isinstance(x, (int, float)) and isfinite(x) for x in (monto, costo, qty, pct)) or qty <= 0 or not 0 <= pct < 100:
        return None
    # Referencia conservadora redondeada hacia arriba; el motor sigue usando
    # su cálculo de comisiones y redondeos efectivo.
    return ceil((monto + costo) / qty / (1 - pct / 100))


def completar_decision(d):
    """Adjuntar la resolución final a la evidencia del autor, sin decidir nada."""
    if d.get("comparacion_elder"):
        d["comparacion_elder"] = {**d["comparacion_elder"], "decision_final": {
            k: d.get(k) for k in ("estado", "accion", "motivo", "cantidad_validada", "vetos")}}


def guardar_decision(c, run_id, d, proy, datos, cartera, estrategia):
    """Llamado en la transacción del log N4, antes de enviar la orden.
    El id de decisión enlaza las órdenes y fills realmente registrados.
    """
    proy = proy or {}
    principal = next((e for e in proy.get("escenarios") or [] if e.get("principal")), None)
    # El escenario completo de la decisión (no el que se prepara para dibujar).
    payload = {k: d.get(k) for k in ("intencion", "estado", "accion", "motivo", "estrategia", "proponente",
                                     "propuesta_original", "cantidad_propuesta", "cantidad_validada", "precio_limite",
                                     "validacion", "vetos", "calculos", "proyeccion", "revision",
                                     "salida_retenida", "tecnica", "comparacion_elder")}
    from .nivel3.decisor import estrategia_proyeccion
    estrategia = estrategia_proyeccion(estrategia, (d.get("proyeccion") or {}).get("oscilador_principal") or "estocastico")
    payload.update(
        registro_id=d["registro_id"], precio_observado=(datos or {}).get("ultimo"),
        parametros=configuracion(d.get("configuracion")),
        parametros_autor=(estrategia.get("configuracion") or {}).get("parametros") or {},
        cartera={k: cartera.get(k) for k in ("saldo_disponible", "mercado_abierto", "tope", "ordenes_pendientes")} | {
            "lotes": [{k: v for k, v in x.items() if k != "de_mas"} for x in cartera.get("lotes") or []]},
        nivel1=_tecnicas(proy),
        nivel2=({"registro_id": proy.get("registro_id"), "estado": proy.get("estado"), "motivo": proy.get("motivo"),
                 "interprete": proy.get("interprete"), "insumos": proy.get("insumos"), "escenario": principal}
                if proy else None),
        origen="original",
    )
    payload["equilibrio_informativo"] = _equilibrio(payload)
    c.execute(sim_audit.insert().values(run_id=run_id, stamp=_stamp(d["corte"]), kind="DECISION",
                                      symbol=d["instrumento"], decision_id=d["registro_id"], data=payload))


def guardar_corte(c, run_id, corte, estrategia, version, resumen):
    c.execute(sim_audit.insert().values(run_id=run_id, stamp=_stamp(corte), kind="CORTE",
                                      data={**resumen, "estrategia": estrategia, "version": version}))


def _filas(c, run_id, desde, hasta, kind=None, symbol=None):
    q = sa.select(sim_audit).where(sim_audit.c.run_id == run_id,
                                  sim_audit.c.stamp >= desde, sim_audit.c.stamp <= hasta)
    if kind:
        q = q.where(sim_audit.c.kind == kind)
    if symbol:
        q = q.where(sim_audit.c.symbol == symbol)
    return [dict(r) for r in c.execute(q.order_by(sim_audit.c.stamp, sim_audit.c.id)).mappings()]


def _fecha(d):
    if date.fromisoformat(d).isoformat() != d:
        raise ValueError("Fecha inválida")
    return d


def _resumen_antiguo(d, day, autor):
    """Solo la evidencia propia del snapshot; nunca mezclar otro run por coincidencia horaria."""
    return {"origen": "resumen_guardado", "registro_id": d.get("registro_id"),
            "stamp": day + " " + d["stamp"], "symbol": d["symbol"], "intencion": d.get("intencion"),
            "estado": d.get("estado"), "accion": d.get("accion"), "motivo": d.get("motivo"), "tecnica": d.get("tecnica"),
            "estrategia": {"id": d.get("autor") or autor, "version": None},
            "propuesta_original": d.get("propuesta"), "cantidad_validada": d.get("cantidad"),
            "precio_limite": d.get("limite"), "vetos": [{"codigo": d["veto"]}] if d.get("veto") else [],
            "calculos": d.get("calculos"), "orden_ids": [d["orden"]] if d.get("orden") is not None else [],
            "nivel1": None, "nivel2": None}


def _decision(row):
    return {**row["data"], "stamp": row["stamp"], "symbol": row["symbol"]}


def _enriquecer_vinculado(c, run, d):
    """Una orden vieja conserva su id de decisión. Recuperar únicamente ese
    vínculo verificable, nunca buscar N1/N2 por coincidencia de hora/empresa.
    """
    ids = d.get("orden_ids") or []
    if not ids:
        return d
    oid = c.scalar(sa.select(sim_orders.c.decision_id).where(sim_orders.c.run_id == run["id"],
                                                            sim_orders.c.id == ids[0]))
    if oid is None:
        return d
    def evento(ident, nivel, tipo):
        if ident is None:
            return None
        return c.execute(sa.select(central_log.c.detail).where(
            central_log.c.id == ident, central_log.c.account_id == run["account_id"],
            central_log.c.symbol == d["symbol"], central_log.c.cut.startswith(d["stamp"].replace(" ", "T")),
            central_log.c.level.in_(nivel), central_log.c.kind == tipo,
            central_log.c.strategy == (d.get("estrategia") or {}).get("id"))).scalar()
    anterior = evento(oid, ("3", "4"), "DECISION")  # hasta la decisión 230 se guardaban con el nivel 3
    if not anterior:
        return d
    d = {**d, **{k: anterior.get(k) for k in ("estrategia", "proponente", "propuesta_original",
                    "cantidad_propuesta", "cantidad_validada", "precio_limite", "validacion", "vetos", "calculos", "proyeccion", "revision",
                                     "salida_retenida")},
         "registro_id": oid, "parametros": configuracion(anterior.get("configuracion")), "origen": "log_vinculado"}
    pid = (anterior.get("proyeccion") or {}).get("registro_id")
    n2 = evento(pid, ("2",), "RESULTADO")
    if n2:
        escenario = next((e for e in n2.get("escenarios") or [] if e.get("principal")), None)
        d["nivel2"] = {"registro_id": pid, "interprete": n2.get("interprete"), "estado": "Registrado",
                       "insumos": n2.get("insumos"), "escenario": escenario}
        punto = next((p for p in (escenario or {}).get("recorrido_temporal") or [] if p.get("tipo") == "CORTE"), None)
        if punto:
            d["precio_observado"] = {k: punto.get(k) for k in ("precio", "hora")}
    d["equilibrio_informativo"] = _equilibrio(d)
    return d


def _ordenes(c, run_id, desde, hasta, *, ids=None, snapshot=None):
    """Órdenes creadas o con ejecuciones en el intervalo, sin estados futuros.
    Si se consulta el pasado, una cancelación final puede no tener fecha en
    la tabla; solo se devuelve el estado conocido en el límite solicitado.
    """
    q = sa.select(sim_orders).where(sim_orders.c.run_id == run_id, sim_orders.c.created_stamp <= hasta)
    if ids is not None:
        if not ids:
            return []
        q = q.where(sim_orders.c.id.in_(ids))
    else:
        con_fills = sa.select(sim_fills.c.order_id).where(sim_fills.c.run_id == run_id,
                                          sim_fills.c.stamp >= desde, sim_fills.c.stamp <= hasta)
        q = q.where(sa.or_(sim_orders.c.created_stamp >= desde, sim_orders.c.id.in_(con_fills)))
    orders = [dict(r) for r in c.execute(q.order_by(sim_orders.c.id)).mappings()]
    # Los fills se obtienen de una sola consulta, por corrida, no de la curva.
    if not orders:
        return []
    fq = sa.select(sim_fills).where(sim_fills.c.run_id == run_id, sim_fills.c.stamp <= hasta)
    if ids is not None:
        fq = fq.where(sim_fills.c.order_id.in_(ids))
    fills = defaultdict(list)
    for f in c.execute(fq.order_by(sim_fills.c.id)).mappings():
        fills[f["order_id"]].append({k: f[k] for k in ("id", "stamp", "qty", "price", "fee")})
    # El estado que constaba en el snapshot, no el estado actual de otra fecha.
    estados = {o["orderId"]: o.get("state") for o in (snapshot or {}).get("orders") or [] if o.get("orderId") is not None}
    resultado = []
    for o in orders:
        ejecuciones = fills[o["id"]]
        filled = sum(f["qty"] for f in ejecuciones)
        estado = estados.get(o["id"]) or ("EJECUTADA" if filled == o["qty"] else
                    "PARCIAL_ESTADO_FINAL_NO_GUARDADO" if filled else "SIN_EJECUCION_ESTADO_NO_GUARDADO")
        resultado.append({k: o[k] for k in ("id", "symbol", "side", "kind", "qty", "limit_price",
                                          "lot_id", "decision_id", "created_stamp")} |
                         {"state": estado, "filled": filled, "fills": ejecuciones})
    return resultado


def corte(c, run, day, stamp, symbol, strategy):
    """Proyección de evidencias de un corte, incluida la causa de no evaluación.
    run ya debe haber sido autorizado por la API.
    """
    if not run or _fecha(day) != stamp[:10] or len(stamp) != 16:
        raise ValueError("Corte inválido")
    filas = jornadas_vista.cortes(c, run["id"], day)
    rows = _filas(c, run["id"], stamp, stamp)
    if not filas or (stamp not in jornadas_vista.marcas(filas) and not rows):
        raise ValueError("No hay corte guardado")
    decisiones = [_decision(r) for r in rows if r["kind"] == "DECISION" and r["symbol"] == symbol]
    ultimo = filas[0].data
    legacy = [_resumen_antiguo(d, day, ultimo.get("strategy")) for d in _resumenes(ultimo, filas[0].stamp)
              if d.get("stamp") == stamp[11:] and d.get("symbol") == symbol]
    ids = {d["registro_id"] for d in decisiones}
    hay_corte_original = any(r["kind"] == "CORTE" for r in rows)
    decisiones += [d for d in legacy if d.get("registro_id") not in ids and not hay_corte_original]
    # decisión 269: con el autor vigente en ese corte van también las ventas de lo que compró otro
    vigente = next((r["data"].get("estrategia") for r in rows if r["kind"] == "CORTE"), None)
    propias = [_enriquecer_vinculado(c, run, d) if d["origen"] == "resumen_guardado" else d
               for d in decisiones if strategy == vigente or (d.get("estrategia") or {}).get("id") == strategy]
    # Las órdenes se relacionan por id exacto y corrida. Se muestra el desenlace
    # hasta el último snapshot de la jornada elegida, separado de la decisión.
    hasta = filas[0].stamp
    d_ids = [d["registro_id"] for d in propias if d.get("registro_id") is not None]
    o_ids = [x for d in propias for x in (d.get("orden_ids") or [])]
    o_ids += [d["revision"]["id"] for d in propias if (d.get("revision") or {}).get("id") is not None]
    if d_ids:
        o_ids += list(c.scalars(sa.select(sim_orders.c.id).where(sim_orders.c.run_id == run["id"],
                                                                sim_orders.c.decision_id.in_(d_ids))))
    ordenes = _ordenes(c, run["id"], stamp, hasta, ids=list(set(o_ids)), snapshot=ultimo)
    muestras = {m["id"]: m for m in _muestras_elder(c, run["id"], stamp[:10], hasta)}
    for d in propias:
        for f in (d.get("comparacion_elder") or {}).get("alternativas", []):
            if f.get("muestra_id") in muestras:
                f["resultado_posterior"] = muestras[f["muestra_id"]]
        d["ordenes"] = [o for o in ordenes if (o["decision_id"] == d.get("registro_id") and d.get("registro_id") is not None)
                        or o["id"] in (d.get("orden_ids") or []) or o["id"] == (d.get("revision") or {}).get("id")]
    return {"stamp": stamp, "symbol": symbol, "strategy": strategy, "decisiones": propias,
            "resumen_corte": next((r["data"] for r in rows if r["kind"] == "CORTE"), None),
            "cobertura": "original" if hay_corte_original else "parcial",
            "hasta_ordenes": hasta, "otros_autores": sorted({d["estrategia"]["id"] for d in decisiones
                                                            if (d.get("estrategia") or {}).get("id") and d["estrategia"]["id"] != strategy})}


def _motivo(d):
    if d.get("vetos"):
        return d["vetos"][0].get("codigo") or "VETO"
    if d.get("salida_retenida"):
        return d["salida_retenida"].get("codigo", "DELTA_PERDIDA_DIARIA")
    return d.get("regla") or (d.get("propuesta_original") or {}).get("regla_determinante") or d.get("motivo") or "Sin motivo guardado"


def _muestras_elder(c, run_id, desde, hasta):
    """El resultado posterior es evidencia aparte, nunca se presenta como conocida al decidir."""
    fin = hasta.replace(" ", "T") + ":00-03:00"
    t = elder_muestras
    filas = c.execute(sa.select(t).where(t.c.run_id == run_id, t.c.corte >= desde,
                                         t.c.corte <= fin)).mappings()
    return [{**dict(f), **({"estado": "PENDIENTE", "neto": None, "factor": None, "resuelta": None, "motivo": None}
                         if not f["resuelta"] or f["resuelta"] > fin else {})} for f in filas]


def _comparacion_compacta(d):
    from .nivel3.elder_comparador import rango_proyeccion
    comp = d.get("comparacion_elder")
    if not comp:
        return None
    return {**comp, "alternativas": [{**{k: v for k, v in f.items() if k not in ("escenario", "propuesta")},
        "rango": rango_proyeccion(f.get("escenario")),
        "accion_propuesta": (f.get("propuesta") or {}).get("accion"),
        "motivo_propuesta": (f.get("propuesta") or {}).get("motivo")} for f in comp["alternativas"]]}


def _compacta(d):
    e = (d.get("nivel2") or {}).get("escenario") or {}
    p = d.get("propuesta_original") or {}
    return ({k: d.get(k) for k in ("origen", "registro_id", "stamp", "symbol", "intencion", "estado", "accion",
                                    "motivo", "tecnica", "estrategia", "precio_limite", "cantidad_validada", "vetos")}
            | {"regla": _motivo(d), "propuesta": p.get("accion"), "comparacion_elder": _comparacion_compacta(d),
               "precio_observado": (d.get("precio_observado") or {}).get("precio"),
               "neto_esperado": (d.get("calculos") or {}).get("neto_esperado"),
               "equilibrio_informativo": d.get("equilibrio_informativo"),
               "marea": e.get("marea"), "oscilador": e.get("oscilador_principal"),
               "onda_activa": e.get("onda_activa"), "gatillo": e.get("gatillo"),
               "stop": p.get("stop"), "saldo": (d.get("cartera") or {}).get("saldo_disponible")})


def _conteo(ds):
    tipos, motivos = Counter(), Counter()
    for d in ds:
        accion = d.get("accion") if d.get("estado") == "DECIDIDA" else d.get("estado")
        tipos[accion or "SIN_ESTADO"] += 1
        if accion in ("ESPERAR", "CANCELAR", "NO_EVALUABLE", "INTERRUMPIDA") or d.get("vetos"):
            motivos[(d.get("intencion") or "?") + " · " + _motivo(d)] += 1
    return {"evaluaciones": len(ds), "acciones": dict(tipos), "motivos": dict(motivos.most_common())}


def _resumenes(vista, stamp):
    """Compatibilidad con snapshots previos al historial diario acumulado."""
    if "dayDecisions" in vista:
        return vista["dayDecisions"] or []
    return [{**d, "stamp": stamp[11:]} for d in vista.get("decisions") or []]


def _saldo(v):
    keys = ("initial", "cash", "reserved", "available", "realized", "openResult", "fees")
    r = {k: v.get(k) for k in keys}
    # Patrimonio según el resultado acumulado del simulador. El abierto aún
    # no considera una futura comisión de salida.
    r["patrimonio_estimado"] = (r["initial"] + r["realized"] + r["openResult"]
        if all(r[k] is not None for k in ("initial", "realized", "openResult")) else None)
    costo, valor, sin_precio, desactualizadas = 0, 0, [], []
    for a in v.get("assets") or []:
        lotes = a.get("lots") or []
        if not lotes:
            continue
        precios = a.get("prices") or []
        precio = precios[-1] if precios else None
        costo += sum(l["cost"] * l["qty"] for l in lotes)
        if precio is None or (len(precios) - 1) in (a.get("missing") or []):
            sin_precio.append(a["symbol"])
        else:
            valor += sum(precio * l["qty"] for l in lotes)
        if a.get("stale"):
            desactualizadas.append(a["symbol"])
    r.update(costo_posiciones=costo, valor_posiciones=None if sin_precio else valor,
             posiciones_sin_precio=sin_precio, posiciones_precio_desactualizado=desactualizadas,
             diferencia_conciliacion=(r["cash"] + valor - r["patrimonio_estimado"]
                if not sin_precio and r["cash"] is not None and r["patrimonio_estimado"] is not None else None))
    return r


def informe(c, run, desde="", hasta=""):
    """Informe de la corrida operativa. Acumular una sola vez por decisión y
    por fill; snapshots de cierre ya son acumulados, no se suman entre días.
    """
    jornadas = list(reversed(jornadas_vista.dias(c, run["id"])))
    if not jornadas:
        raise ValueError("No hay jornadas guardadas.")
    desde, hasta = _fecha(desde or jornadas[0]["day"]), _fecha(hasta or jornadas[-1]["day"])
    if desde > hasta:
        raise ValueError("El inicio debe ser anterior o igual al fin.")
    elegidas = [j for j in jornadas if desde <= j["day"] <= hasta]
    if not elegidas:
        raise ValueError("No hay jornadas en ese intervalo.")
    final = elegidas[-1]["stamp"]
    previas = [j for j in jornadas if j["day"] < desde]
    vista_previa = jornadas_vista.ultimo(c, run["id"], previas[-1]["day"]).data if previas else None
    anterior = _saldo(vista_previa) if vista_previa is not None else None
    dias, decisiones = [], []
    for j in elegidas:
        day = j["day"]
        vista = jornadas_vista.ultimo(c, run["id"], day).data
        registros = _filas(c, run["id"], day + " 00:00", j["stamp"])
        ds = [_decision(r) for r in registros if r["kind"] == "DECISION"]
        cortes = [r for r in registros if r["kind"] == "CORTE"]
        ids = {d["registro_id"] for d in ds}
        auditados = {r["stamp"][11:] for r in cortes}
        # No contar dos veces las decisiones que también aparecen en el gráfico.
        ds += [_resumen_antiguo(d, day, vista.get("strategy")) for d in _resumenes(vista, j["stamp"])
               if d.get("registro_id") not in ids and d.get("stamp") not in auditados]
        ds.sort(key=lambda d: (d["stamp"], d["symbol"], d.get("registro_id") or 0))
        # Exportación compacta, no repetir todas las técnicas y escenarios
        # para decenas de miles de decisiones. El detalle queda en cada corte.
        decisiones.extend(_compacta(d) for d in ds)
        saldo = _saldo(vista)
        base = anterior or {"realized": 0, "fees": 0, "patrimonio_estimado": saldo["initial"]}
        def diferencia(k):
            return saldo[k] - base[k] if saldo.get(k) is not None and base.get(k) is not None else None
        marcas = {x[11:] for x in jornadas_vista.marcas(jornadas_vista.cortes(c, run["id"], day))}
        empresas, prev = {}, {a["symbol"]: a.get("realized") for a in (vista_previa or {}).get("assets") or []}
        for a in vista.get("assets") or []:
            s = a["symbol"]
            previo = prev.get(s) if vista_previa is not None else 0
            empresas[s] = {**_conteo([d for d in ds if d["symbol"] == s]), "realizado_acumulado": a.get("realized"),
                           "realizado_del_dia": a["realized"] - previo if a.get("realized") is not None and previo is not None else None,
                           "abierto": a.get("openResult"), "lotes_abiertos": len(a.get("lots") or [])}
        for s in {d["symbol"] for d in ds} - empresas.keys():
            empresas[s] = _conteo([d for d in ds if d["symbol"] == s])
        dias.append({"day": day, "hasta": j["stamp"], "saldo": saldo,
                     "patrimonio_variacion": diferencia("patrimonio_estimado"),
                     "realizado_del_dia": diferencia("realized"), "comisiones_del_dia": diferencia("fees"),
                     "cortes_originales": len(auditados), "cortes_guardados": len(marcas | auditados),
                     "cortes": [{"stamp": r["stamp"], **r["data"]} for r in cortes],
                     "empresas": empresas, **_conteo(ds)})
        anterior, vista_previa = saldo, vista
    ordenes = _ordenes(c, run["id"], desde + " 00:00", final, snapshot=vista_previa)
    fills = [(o, f) for o in ordenes for f in o["fills"] if desde <= f["stamp"][:10] <= hasta]
    for dia in dias:
        fd = [(o, f) for o, f in fills if f["stamp"][:10] == dia["day"]]
        dia["ordenes_nuevas"] = sum(o["created_stamp"][:10] == dia["day"] for o in ordenes)
        dia["ejecuciones"] = len(fd)
        dia["compradas"] = sum(f["qty"] for o, f in fd if o["side"] == "COMPRA")
        dia["vendidas"] = sum(f["qty"] for o, f in fd if o["side"] == "VENTA")
        por_empresa = defaultdict(list)
        for o, f in fd:
            por_empresa[o["symbol"]].append((o, f))
        for symbol, fs in por_empresa.items():
            m = dia["empresas"].setdefault(symbol, _conteo([]))
            m.update(ejecuciones=len(fs), compradas=sum(f["qty"] for o, f in fs if o["side"] == "COMPRA"),
                     vendidas=sum(f["qty"] for o, f in fs if o["side"] == "VENTA"),
                     comisiones=sum(f["fee"] for _, f in fs))

    grupos = defaultdict(list)
    for d in decisiones:
        grupos[(d.get("estrategia") or {}).get("id") or "desconocida"].append(d)
    return {"desde": desde, "hasta": hasta, "ultimo_corte": final, "moneda": "ARS", "unidad_importes": "centavos",
            "alcance": "estrategias que realmente decidieron en esta corrida, no comparaciones",
            "cobertura": {"originales": sum(d["origen"] == "original" for d in decisiones),
                          "solo_resumen": sum(d["origen"] != "original" for d in decisiones),
                          "advertencia": "Los días anteriores a la captura pueden tener evidencia resumida o faltante; no se recalculan."},
            "resumen": {**_conteo(decisiones), "estrategias": {s: _conteo(ds) for s, ds in grupos.items()},
                        "ordenes_nuevas": sum(o["created_stamp"][:10] >= desde for o in ordenes),
                        "ordenes_con_ejecucion": len({o["id"] for o, _ in fills}),
                        "ejecuciones": len(fills), "comisiones_ejecuciones": sum(f["fee"] for _, f in fills),
                        "compradas": sum(f["qty"] for o, f in fills if o["side"] == "COMPRA"),
                        "vendidas": sum(f["qty"] for o, f in fills if o["side"] == "VENTA"),
                        "saldo_final": dias[-1]["saldo"]},
            "dias": dias, "decisiones": decisiones, "ordenes": ordenes,
            "muestras_elder": _muestras_elder(c, run["id"], desde, final)}
