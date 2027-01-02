"""Ciclo de un corte (nivel 5 del recorrido de punta a punta, decisiones 59 y 230).

Orden de cada corte: 1) el intermediario ejecuta lo que el mercado permitió desde el corte anterior (y,
si la estrategia corta pérdidas, se mira el stop en la barra de 5 minutos que quedó entre los dos cortes, decisión 134); 2) ventas
primero y compras después: por cada instrumento e intención el nivel 4 pide la decisión del autor al nivel 3 (que
pide la proyección al nivel 2, y este las técnicas al nivel 1), le aplica los límites de dinero y, si corresponde, envía una orden; 3) al cierre lo pendiente vence. Todo queda en
el log central. Si una dependencia crítica falla (nivel 2 o proponente) el corte se interrumpe (I-040)."""

import sqlalchemy as sa

from . import central_log as log
from . import auditoria_operativa, ritmo, settings
from .intermediario import simulado
from .nivel3 import salidas
from .nivel4.autorizador import autorizar, salida_del_autor
from .nivel4.horario import primer_precio, se_puede_operar
from .simulation_inputs import (
    APERTURA,
    CIERRE,
    ZONA,
    datos_nivel1,
    hasta_el_cierre,
    indice_barra,
    mercado_abierto,
    minutos,
    precio_actual,
)
from .store import sim_cuts, sim_runs
from .strategies import label, quien_cuida, repartir


class _Simulado:
    enviar = staticmethod(simulado.enviar)
    cancelar = staticmethod(simulado.cancelar)


def pasos_del_corte(assets, carteras):
    """Ventas primero y compras después (orquestador). En cada lado, primero se revisa cada orden pendiente de la
    empresa (decisión 106) y después se evalúa una operación nueva: una venta solo con lotes libres; una compra solo
    si no había una compra pendiente (un objetivo de compra activo por empresa, I-030; se revisó en su lugar)."""
    pasos = []
    for lado, intencion in (("VENTA", "VENTA"), ("COMPRA", "COMPRA")):
        for a in assets:
            if a.get("stale"):
                continue  # decisión 135: IOL no dio su precio en este corte; no se decide con uno viejo
            cartera = carteras[a["symbol"]]
            pendientes = [o for o in cartera.get("ordenes_pendientes") or [] if o["lado"] == lado]
            pasos += [(intencion, a, o) for o in pendientes]
            nueva = cartera["lotes"] if lado == "VENTA" else not pendientes and not a.get("archived")  # decisión 159: archivada, solo se cierra
            if nueva:
                pasos.append((intencion, a, None))
    return pasos


def vigilar_stops(c, account_id, stamp, assets, strategy, config, mode, run_id):
    """El stop de Aziz es el cierre de una barra de 5 minutos y los cortes son cada 10 o lo que se elija: acá se miran las barras que
    quedaron en el medio. Con lo que se sabía en cada una; si perdió el stop, la venta sale en ese momento y se ejecuta en la barra
    siguiente. Con cortes cada 5 no hay ninguna."""
    if not salidas.parametros(strategy).get("salida_en_stop") and not any(
            salidas.parametros(quien_cuida(autor, strategy)[0]).get("salida_en_stop") for autor in {a for _, a in simulado.autores_de_lotes(c, run_id)}):
        return
    ultima = indice_barra(stamp)
    anterior = c.scalar(sa.select(sa.func.max(sim_cuts.c.stamp)).where(sim_cuts.c.run_id == run_id, sim_cuts.c.stamp < stamp))
    vigilada = c.scalar(sa.select(sim_runs.c.watched_stamp).where(sim_runs.c.id == run_id))
    ultimo_visto = max(anterior or "", vigilada or "")
    vista = indice_barra(ultimo_visto) if ultimo_visto and ultimo_visto[:10] == stamp[:10] else 0
    for barra in range(max(1, vista + 1, ultima - ritmo.cada_simulada(c, account_id, strategy) // 5 + 1), ultima):
        _stops_en(c, account_id, stamp, APERTURA + 5 * barra, assets, strategy, config, mode, run_id)


def _stops_en(c, account_id, stamp, m, assets, strategy, config, mode, run_id):
    """Cumple órdenes y mira los stops con lo que se sabía en ese minuto del día."""
    barra, previo = (m - APERTURA) // 5, f"{stamp[:10]} {m // 60:02d}:{m % 60:02d}"
    corte = f"{previo[:10]}T{previo[11:]}:00{ZONA}"
    assets = [simulado.hasta_el_minuto({**a, "prices": a["prices"][:barra + 1], "volume": a["volume"][:barra + 1],
               **{k: a[k][:barra + 1] for k in ("lows", "highs", "volume_day") if k in a}}, m - APERTURA) for a in assets]
    _retirar_ajenas(c, account_id, run_id, previo, strategy)
    simulado.procesar(c, account_id, run_id, previo, {a["symbol"]: a for a in assets}, config)
    for a in assets:
        if barra >= len(a["prices"]) or barra in (a.get("missing") or ()):
            continue
        cartera = simulado.cartera(c, run_id, a["symbol"], config, mercado_abierto(previo))
        ventas = [o for o in cartera["ordenes_pendientes"] if o["lado"] == "VENTA" and o["tipo"] == "PROGRAMADA" and o["lote"]]
        if not cartera["lotes"] and not ventas:
            continue
        datos, balance = datos_nivel1(a, previo), simulado.resultado_del_dia_empresa(c, run_id, a["symbol"], previo[:10])
        for orden, lote in [(o, o["lote"]) for o in ventas] + [(None, x) for x in cartera["lotes"]]:
            cuida, _ = quien_cuida(lote.get("autor"), strategy)
            if not salidas.parametros(cuida).get("salida_en_stop"):
                continue
            with hasta_el_cierre(a):
                forzada, _ = salida_del_autor(cuida, [lote], precio_actual(a), corte, datos, config, balance)
            if not forzada or forzada["salida_obligada"] != "STOP":
                continue
            with hasta_el_cierre(a):
                autorizar(c, account_id, intencion="VENTA", instrumento={"simbolo": a["symbol"], "moneda": "ARS"}, corte=corte, datos=datos,
                          cartera={**cartera, "lotes": [] if orden else [lote]}, estrategia=cuida, config=config, day=previo[:10],
                          mode=mode, intermediario=_Simulado, run_id=run_id, revision=orden)


def _retirar_ajenas(c, account_id, run_id, stamp, strategy):
    """Un corte ya empezado cuando se cambió de autor pudo enviar una compra del anterior: no llega a cumplirse (decisión 269)."""
    vigente = label(strategy)[0]
    if vigente:
        simulado.retirar_compras(c, account_id, run_id, stamp, vigente, "Cambiaste de estrategia: lo que no se había comprado se cancela.")


def run_cut(c, account_id, stamp, snapshot, strategy, mode="simulacion", run_id=None):
    day, clock = stamp.split()
    corte = f"{day}T{clock}:00{ZONA}"
    assets = snapshot["assets"]
    config = simulado.con_saldo_real(settings.values(c, account_id), snapshot)
    abierto = mercado_abierto(stamp)
    if run_id:
        _retirar_ajenas(c, account_id, run_id, stamp, strategy)
        vigilar_stops(c, account_id, stamp, assets, strategy, config, mode, run_id)
        simulado.procesar(c, account_id, run_id, stamp, {a["symbol"]: a for a in assets}, config)
    carteras = {a["symbol"]: simulado.cartera(c, run_id, a["symbol"], config, abierto) if run_id
                else {"saldo_disponible": snapshot["available"], "lotes": [], "mercado_abierto": abierto}
                for a in assets}
    # fuera de la ventana no se evalúan nuevas operaciones (orquestador §1); igual se ejecuta y se vence lo pendiente
    desde = primer_precio(assets) if mode == "simulacion" else APERTURA  # decisión 280: en Real se cuenta desde la apertura
    pasos = pasos_del_corte(assets, carteras) if se_puede_operar(stamp, config, desde) and not snapshot.get("closed_early") else []  # el marco del nivel 4 (decisión 239)
    # decisión 269: cada lote lo vende el autor que lo compró; comprar, solo el vigente
    pasos = [(intencion, a, orden, cuida, otro) for intencion, a, orden in pasos for cuida, otro, _ in (
        [(strategy, None, None)] if intencion == "COMPRA" else
        repartir([orden.get("lote") or {}] if orden else carteras[a["symbol"]]["lotes"], strategy))]
    datos = {a["symbol"]: datos_nivel1(a, stamp) for a in assets}
    if run_id:
        from .nivel3 import elder_comparador
        elder_comparador.resolver(c, run_id, corte, datos)
    decisiones = []
    revisados = {o["id"] for _, _, o, _, _ in pasos if o}
    empresas = sum(not a.get("archived") for a in assets)
    for pos, (intencion, asset, orden, cuida, otro) in enumerate(pasos):
        # la cartera se vuelve a leer: una compra anterior de este mismo corte ya reservó saldo
        cartera = simulado.cartera(c, run_id, asset["symbol"], config, abierto) if run_id else carteras[asset["symbol"]]
        if orden:
            orden = next((o for o in cartera["ordenes_pendientes"] if o["id"] == orden["id"]), None)
            if orden is None:
                continue  # ya no está pendiente: nada que revisar
        elif intencion == "VENTA":
            # el lote de una venta recién revisada (mantenida, cambiada o cancelada) no se vuelve a ofrecer en el corte
            reservados = {(o.get("lote") or {}).get("id") for o in carteras[asset["symbol"]].get("ordenes_pendientes") or []
                          if o["id"] in revisados}
            cartera = {**cartera, "lotes": [x for x in cartera["lotes"] if x["id"] not in reservados and quien_cuida(x.get("autor"), strategy)[1] == otro]}
            if not cartera["lotes"]:
                continue
        if intencion == "COMPRA" and run_id:  # se vuelve a calcular en cada compra, como el saldo
            cartera["tope"] = simulado.tope_por_empresa(c, run_id, asset["symbol"], config, empresas)
            if salidas.parametros(cuida).get("capital_maximo_operacion_pct"):  # decisión 285: el autor calcula el tamaño sobre toda la cuenta
                cartera |= {"patrimonio": simulado.patrimonio(c, run_id, config), "vendio_hoy": simulado.vendio_hoy(c, run_id, asset["symbol"], day)}
        if otro:
            cartera = {**cartera, "otro_autor": otro}
        with hasta_el_cierre(asset):
            decision = autorizar(
                c, account_id, intencion=intencion, instrumento={"simbolo": asset["symbol"], "moneda": "ARS"},
                corte=corte, datos=datos[asset["symbol"]], cartera=cartera, estrategia=cuida, config=config,
                day=day, mode=mode, intermediario=_Simulado if run_id else None, run_id=run_id, revision=orden)
        otras = decision.pop("otras", [])  # decisión 284: compras vendidas juntas
        decisiones += [decision, *otras]
        if (decision.get("propuesta_original") or {}).get("salida_obligada") and decision.get("orden_id") and not orden:
            pasos.insert(pos + 1, (intencion, asset, None, cuida, otro))  # decisión 127: puede haber otro lote que también tenga que salir
        if decision["estado"] == "INTERRUMPIDA":
            name, version = label(strategy)
            log.record(c, account_id, day=day, mode=mode, level="5", component="nivel5", cut=corte,
                       kind=log.INCIDENCIA, result="INTERRUMPIDO", code="CICLO_INTERRUMPIDO",
                       severity="CRITICA", origin_id=decision.get("incidencia_id"), symbol=asset["symbol"],
                       reason=f"Se interrumpió el corte: falló una dependencia crítica en {intencion} de {asset['symbol']}.",
                       strategy=name, strategy_version=version,
                       detail={"pendientes": [f"{i} {a['symbol']}" for i, a, *_ in pasos[len(decisiones):]]})
            break
    if run_id and (minutos(stamp) >= CIERRE or snapshot.get("closed_early")):  # decisión 194: también si la bolsa cerró antes
        simulado.cerrar_rueda(c, account_id, run_id, stamp)
    _registrar_resumen(c, account_id, day, corte, mode, strategy, decisiones, len(pasos), run_id, config)
    return decisiones


def resumen(decisiones, previstos):
    """Consolidación del corte (paso 4 de la secuencia del orquestador): cuántas decisiones de cada tipo."""
    cuenta = {}
    for d in decisiones:
        clave = d["accion"] if d["estado"] == "DECIDIDA" else d["estado"]
        cuenta[clave] = cuenta.get(clave, 0) + 1
    interrumpido = any(d["estado"] == "INTERRUMPIDA" for d in decisiones)
    return {"resultado": "INTERRUMPIDO" if interrumpido else "COMPLETO", "previstas": previstos,
            "evaluadas": len(decisiones), "por_tipo": cuenta,
            "ordenes_enviadas": sum(1 for d in decisiones if d.get("orden_id"))}


def _registrar_resumen(c, account_id, day, corte, mode, strategy, decisiones, previstos, run_id, config):
    r = resumen(decisiones, previstos)
    if run_id:
        efectivo, reservado, disponible = simulado.saldo(c, run_id, config)
        r["saldo"] = {"efectivo": efectivo, "reservado": reservado, "disponible": disponible}
        r["pendientes"] = len(simulado.pendientes(c, run_id))
    name, version = label(strategy)
    if run_id and not log.EN_SILENCIO.get():
        auditoria_operativa.guardar_corte(c, run_id, corte, name, version, r)
    tipos = ", ".join(f"{k} {v}" for k, v in sorted(r["por_tipo"].items())) or "sin decisiones"
    log.record(c, account_id, day=day, mode=mode, level="5", component="nivel5", cut=corte, kind=log.RESULTADO,
               result=r["resultado"], strategy=name, strategy_version=version, detail=r,
               reason=f"Corte {r['resultado'].lower()}: {r['evaluadas']} de {previstos} evaluaciones ({tipos}); "
                      f"{r['ordenes_enviadas']} órdenes enviadas.")
