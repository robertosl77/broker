"""Selección mecánica de ondas Elder (decisión 296); no autoriza órdenes.

Muestras contrafactuales prospectivas: cada alternativa elegible se observa
durante una hora con cierres de cinco minutos, sin órdenes ni fills inventados.
Los importes son centavos. Nunca se usa una muestra futura o de otra corrida.
"""
from datetime import datetime, timedelta
from hashlib import sha256
import json
from math import isfinite

import sqlalchemy as sa

from .. import costos, seguimiento
from ..simulation_inputs import CIERRE_DEL_DIA, minutos
from ..store import elder_muestras, sim_runs
from .proponente import _esperar, principal

VERSION = "1"
RESPALDO = "estocastico"


def alcance(corte):
    fin = datetime.fromisoformat(corte) + timedelta(minutes=seguimiento.HORIZONTE_MIN)
    return fin.isoformat() if minutos(fin.isoformat()) <= CIERRE_DEL_DIA.get() and fin.date().isoformat() == corte[:10] else None


def rango_proyeccion(e):
    """Rango explícito N2, o extremos de su recorrido validado; no se extrapola."""
    e = e or {}
    rango = e.get("rango_proyectado")
    if rango:
        return {**rango, "fuente": "rango_n2"}
    if e.get("objetivo_precio") is not None:
        puntos = [p.get("precio") for p in e.get("recorrido_temporal") or []]
        if len(puntos) >= 2 and all(isinstance(v, (int, float)) and isfinite(v) and v > 0 for v in puntos):
            return {"minimo": min(puntos), "maximo": max(puntos), "fuente": "recorrido_n2"}
    return None


def plan(entrada, propuesta):
    """Potencial neto de comprar, o ventaja de vender ahora vs mantener el lote.
    Un rango es una estimación, nunca un precio garantizado.
    """
    rango = rango_proyeccion(principal(entrada["proyeccion"])) or {}
    bajo, alto, fuente = rango.get("minimo"), rango.get("maximo"), rango.get("fuente")
    precio, q = propuesta.get("precio"), propuesta.get("cantidad")
    if not all(isinstance(x, (int, float)) and isfinite(x) and x > 0 for x in (bajo, alto, precio, q)):
        return None
    config, dia = entrada["config"], entrada["corte"][:10]
    if propuesta.get("accion") == "COMPRAR":
        stop = propuesta.get("stop")
        if not isinstance(stop, (int, float)) or not 0 < stop < precio < alto:
            return None
        compra = config.get("nivel3.comision_compra_pct") or 0
        lote = {"costo": precio*q + costos.costo(precio*q, compra), "cantidad": q, "abierto": dia}
        venta = costos._pct_venta(lote, config, dia)
        ganancia = costos.neto_venta(lote, q, alto, config, dia)[0]
        perdida = -costos.neto_venta(lote, q, stop, config, dia)[0]
        p = {"lado": "COMPRA", "entrada": precio, "objetivo": alto, "stop": stop,
             "comision_compra_pct": compra, "comision_venta_pct": venta}
    elif propuesta.get("accion") == "VENDER" and bajo <= precio <= alto:
        lote = next((l for l in entrada["lotes"] if l["id"] == propuesta.get("lote")), None)
        if lote is None:
            return None
        lote = costos.con_lo_de_mas(lote, q)
        q = lote["cantidad"]
        venta = costos._pct_venta(lote, config, dia)
        ahora = costos.neto_venta(lote, q, precio, config, dia)[0]
        ganancia = ahora - costos.neto_venta(lote, q, bajo, config, dia)[0]
        perdida = costos.neto_venta(lote, q, alto, config, dia)[0] - ahora
        p = {"lado": "VENTA", "entrada": precio, "objetivo": bajo, "stop": alto,
             "comision_venta_pct": venta, "neto_lote_ahora": ahora}
    else:
        return None
    return {**p, "cantidad": q, "ganancia_potencial": ganancia, "perdida_potencial": perdida,
            "minimo_n2": bajo, "maximo_n2": alto, "fuente_rango": fuente}


def resultado(plan, precios):
    """Proxy observado: entrada al primer cierre que alcanza el gatillo,
    salida al primer cierre que cruza objetivo/stop o al último de la hora.
    No operar si el primer cierre ya está por encima del objetivo.
    """
    q, entrada, objetivo, stop = (plan[k] for k in ("cantidad", "entrada", "objetivo", "stop"))
    neto_venta = lambda precio: precio*q - costos.costo(precio*q, plan["comision_venta_pct"])
    if plan["lado"] == "VENTA":
        return neto_venta(entrada) - neto_venta(precios[-1]), "VENTA_VS_MANTENER"
    for i, precio in enumerate(precios):
        if precio >= entrada:
            if precio >= objetivo:
                return 0, "GATILLO_SOBREPASADO"
            pagado = precio*q + costos.costo(precio*q, plan["comision_compra_pct"])
            salida = next((v for v in precios[i+1:] if v <= stop or v >= objetivo), precios[-1])
            return neto_venta(salida) - pagado, "ENTRADA_OBSERVADA"
    return 0, "SIN_ENTRADA"


def resolver(c, run_id, corte, datos):
    """Cerrar únicamente ventanas completas ya transcurridas. Omite barras faltantes."""
    t = elder_muestras
    filas = c.execute(sa.select(t).where(t.c.run_id == run_id, t.c.estado == "PENDIENTE",
                                         t.c.hasta <= corte)).mappings().all()
    for f in filas:
        inicio, fin = map(datetime.fromisoformat, (f["corte"], f["hasta"]))
        observadas = {b["t"]: b["c"] for b in (datos.get(f["symbol"], {}).get("intradiaria") or {}).get("barras", [])
                      if b.get("t") and b.get("c") is not None}
        grilla = inicio.replace(second=0, microsecond=0, minute=inicio.minute//seguimiento.PASO_MIN*seguimiento.PASO_MIN)
        tiempos = [(grilla + timedelta(minutes=i)).isoformat() for i in range(seguimiento.PASO_MIN, seguimiento.HORIZONTE_MIN+1, seguimiento.PASO_MIN)]
        completa = inicio.date().isoformat() == corte[:10] and all(x in observadas for x in tiempos) and fin <= datetime.fromisoformat(corte)
        p = f["plan"]
        neto, motivo = resultado(p, [observadas[x] for x in tiempos]) if completa else (None, "VENTANA_INCOMPLETA")
        factor = (neto / (p["ganancia_potencial"] if neto > 0 else p["perdida_potencial"]) if neto else 0) if completa else None
        c.execute(t.update().where(t.c.id == f["id"]).values(estado="RESUELTA" if completa else "OMITIDA",
                     resuelta=corte, neto=neto, factor=factor, motivo=motivo))


def contexto(c, run_id, corte, estrategia, config):
    if not run_id:
        return None
    run = c.execute(sa.select(sim_runs.c.source, sim_runs.c.replay, sim_runs.c.random_from)
                    .where(sim_runs.c.id == run_id)).mappings().one_or_none()
    if run is None:
        return None
    origen = "iol" if run["source"] == "iol" else "replay" if run["replay"] and (not run["random_from"] or corte[:10] < run["random_from"]) else "azar"
    params = {k: v for k, v in (estrategia.get("configuracion") or {}).get("parametros", {}).items() if k != "oscilador_principal"}
    # No mezclar fuentes, versiones ni cambios de parámetros que cambien una señal/costo.
    claves = {k: v for k, v in config.items() if k.startswith(("tecnica.", "nivel3.comision_", "nivel3.cantidad_maxima"))}
    # Mantener la firma histórica de los dos motores mecánicos, y aislar las
    # muestras de los demás pares y modelos locales.
    motores = (config.get("nivel2.interprete") or "mecanico", config.get("nivel3.proponente") or "mecanico")
    if motores != ("mecanico", "mecanico"):
        claves.update({"motores": motores, "ollama.modelo": config.get("ollama.modelo")})
    firma = sha256(json.dumps([VERSION, origen, estrategia.get("identificacion"), params, estrategia.get("nivel_1"), claves],
                             sort_keys=True, default=str).encode()).hexdigest()
    return firma


def evidencia(c, run_id, firma, simbolo, lado, oscilador, corte, p, minimo, *, registrar=True, antes_del_corte=False):
    t = elder_muestras
    filtros = (t.c.run_id == run_id, t.c.firma == firma, t.c.symbol == simbolo,
               t.c.lado == lado, t.c.oscilador == oscilador)
    n, ganadoras, perdedoras, suma_pos, suma_neg = (0, 0, 0, 0, 0)
    if firma:
        n, ganadoras, perdedoras, suma_pos, suma_neg = c.execute(sa.select(
            sa.func.count(t.c.factor),
            sa.func.coalesce(sa.func.sum(sa.case((t.c.factor > 0, 1), else_=0)), 0),
            sa.func.coalesce(sa.func.sum(sa.case((t.c.factor < 0, 1), else_=0)), 0),
            sa.func.coalesce(sa.func.sum(sa.case((t.c.factor > 0, t.c.factor), else_=0)), 0),
            sa.func.coalesce(sa.func.sum(sa.case((t.c.factor < 0, -t.c.factor), else_=0)), 0)
        ).where(*filtros, t.c.estado == "RESUELTA", t.c.resuelta < corte if antes_del_corte else t.c.resuelta <= corte)).one()
    # Frecuencias observadas y magnitud media relativa a los extremos del plan
    # histórico; los casos sin entrada cuentan como neutros. No son garantías.
    pos, neg = suma_pos/n if n else None, suma_neg/n if n else None
    esperado = (round(pos*p["ganancia_potencial"] - neg*p["perdida_potencial"])
                if n >= minimo and minimo > 0 else None)
    muestra_id = None
    if registrar and firma and (hasta := alcance(corte)):
        # Ventanas no superpuestas incluso si el barrido corre cada minuto.
        ocupada = c.scalar(sa.select(t.c.id).where(*filtros, sa.or_(t.c.hasta > corte, t.c.corte == corte)).limit(1))
        if ocupada is None:
            muestra_id = c.execute(t.insert().values(run_id=run_id, firma=firma, symbol=simbolo, lado=lado,
                oscilador=oscilador, corte=corte, hasta=hasta, estado="PENDIENTE", plan=p)).inserted_primary_key[0]
    return {"muestras": n, "ganadoras": ganadoras, "perdedoras": perdedoras,
            "neutras": n-ganadoras-perdedoras, "frecuencia_ganancia": ganadoras/n if n else None,
            "frecuencia_perdida": perdedoras/n if n else None,
            "factor_ganancia": pos, "factor_perdida": neg, "esperanza_neta": esperado, "muestra_id": muestra_id}


def elegir(fichas, *, revision=False):
    """Devuelve índice de la evidencia seleccionada, motivo y si debe esperar.
    Los candidatos sin evidencia suficiente nunca reciben probabilidades ficticias.
    """
    respaldo = next(i for i, f in enumerate(fichas) if f["oscilador"] == RESPALDO)
    if revision:
        return respaldo, "Revisión: se conserva la regla de la orden pendiente, sin cambiarla por rentabilidad hipotética.", False
    validas = [i for i, f in enumerate(fichas) if f.get("elegible")]
    comparables = [i for i in validas if fichas[i].get("esperanza_neta") is not None]
    if comparables:
        mejor = max(comparables, key=lambda i: (fichas[i]["esperanza_neta"], -fichas[i]["plan"]["perdida_potencial"], i == respaldo))
        if fichas[mejor]["esperanza_neta"] > 0:
            return mejor, "Mayor esperanza neta positiva entre las alternativas con evidencia suficiente; desempate por menor riesgo.", False
        return mejor, "Ninguna alternativa calibrada tiene esperanza neta positiva.", True
    if respaldo in validas or fichas[respaldo].get("respaldo_valido"):
        return respaldo, "Respaldo transitorio: no hay esperanza cuantificable con evidencia suficiente; se conserva la propuesta estocástica aprobada, sujeta a N4.", False
    return respaldo, "Sin alternativa calibrada y sin operación elegible del estocástico de respaldo.", True


def descartar(fichas, elegida, motivo, esperar):
    for i, f in enumerate(fichas):
        f["seleccionada"] = i == elegida and not esperar
        if i == elegida:
            f["resolucion"] = motivo
        elif "Revisión:" in motivo:
            f["resolucion"] = "Se conserva el criterio de la orden pendiente; no corresponde comparar rentabilidad."
        elif not f.get("elegible"):
            f["resolucion"] = f.get("motivo_no_elegible") or "No cumple las reglas de Elder."
        elif f.get("esperanza_neta") is None:
            f["resolucion"] = "Sin evidencia suficiente para superar el criterio vigente."
        else:
            f["resolucion"] = "Menor esperanza neta, riesgo superior en empate o prioridad de desempate."
