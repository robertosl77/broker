"""Ciclo de un corte (nivel 4 del recorrido de punta a punta, decisión 59).

Orden de cada corte: 1) el intermediario ejecuta lo que el mercado permitió desde el corte anterior; 2) ventas
primero y compras después: por cada instrumento e intención el nivel 3 decide (pide la proyección al nivel 2 y
este las técnicas al nivel 1) y, si corresponde, envía una orden; 3) al cierre lo pendiente vence. Todo queda en
el log central. Si una dependencia crítica falla (nivel 2 o proponente) el corte se interrumpe (I-040)."""

from . import central_log as log
from . import settings
from .intermediario import simulado
from .nivel3.decisor import decidir
from .simulation_inputs import CIERRE, ZONA, datos_nivel1, mercado_abierto, minutos
from .strategies import label


class _Simulado:
    enviar = staticmethod(simulado.enviar)


def run_cut(c, account_id, stamp, snapshot, strategy, mode="simulacion", run_id=None):
    day, clock = stamp.split()
    corte = f"{day}T{clock}:00{ZONA}"
    assets = snapshot["assets"]
    config = settings.values(c)
    abierto = mercado_abierto(stamp)
    if run_id:
        simulado.procesar(c, account_id, run_id, stamp, {a["symbol"]: (a["prices"], a["volume"]) for a in assets}, config)
    carteras = {a["symbol"]: simulado.cartera(c, run_id, a["symbol"], config, abierto) if run_id
                else {"saldo_disponible": snapshot["available"], "lotes": [], "mercado_abierto": abierto}
                for a in assets}
    pasos = [("VENTA", a) for a in assets if carteras[a["symbol"]]["lotes"]] + [("COMPRA", a) for a in assets]
    datos = {a["symbol"]: datos_nivel1(a, stamp) for a in assets}
    decisiones = []
    for intencion, asset in pasos:
        # la cartera se vuelve a leer: una compra anterior de este mismo corte ya reservó saldo
        cartera = simulado.cartera(c, run_id, asset["symbol"], config, abierto) if run_id else carteras[asset["symbol"]]
        decision = decidir(
            c, account_id, intencion=intencion, instrumento={"simbolo": asset["symbol"], "moneda": "ARS"},
            corte=corte, datos=datos[asset["symbol"]], cartera=cartera, estrategia=strategy, config=config,
            day=day, mode=mode, intermediario=_Simulado if run_id else None, run_id=run_id)
        decisiones.append(decision)
        if decision["estado"] == "INTERRUMPIDA":
            name, version = label(strategy)
            log.record(c, account_id, day=day, mode=mode, level="4", component="nivel4", cut=corte,
                       kind=log.INCIDENCIA, result="INTERRUMPIDO", code="CICLO_INTERRUMPIDO",
                       severity="CRITICA", origin_id=decision.get("incidencia_id"), symbol=asset["symbol"],
                       reason=f"Se interrumpió el corte: falló una dependencia crítica en {intencion} de {asset['symbol']}.",
                       strategy=name, strategy_version=version,
                       detail={"pendientes": [f"{i} {a['symbol']}" for i, a in pasos[len(decisiones):]]})
            break
    if run_id and minutos(stamp) >= CIERRE:
        simulado.cerrar_rueda(c, account_id, run_id, stamp)
    return decisiones
