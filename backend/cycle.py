"""Ciclo de un corte (nivel 4 del recorrido de punta a punta, decisión 59).

Ventas primero y compras después. Por cada instrumento e intención pide la decisión al nivel 3, que pide la
proyección al nivel 2 y este las técnicas al nivel 1; todo queda en el log central. Si una dependencia crítica
falla (nivel 2 o proponente) el corte se interrumpe y no se procesa nada más (I-040)."""

from . import central_log as log
from . import settings
from .nivel3.decisor import decidir
from .simulation_inputs import ZONA, cartera_nivel3, datos_nivel1
from .strategies import label


def run_cut(c, account_id, stamp, snapshot, strategy, mode="simulacion"):
    day, clock = stamp.split()
    corte = f"{day}T{clock}:00{ZONA}"
    assets = snapshot["assets"]
    config = settings.values(c)
    pasos = [("VENTA", a) for a in assets if a.get("lots")] + [("COMPRA", a) for a in assets]
    datos = {a["symbol"]: datos_nivel1(a, stamp) for a in assets}
    decisiones = []
    for intencion, asset in pasos:
        decision = decidir(
            c, account_id, intencion=intencion, instrumento={"simbolo": asset["symbol"], "moneda": "ARS"},
            corte=corte, datos=datos[asset["symbol"]], cartera=cartera_nivel3(snapshot, asset),
            estrategia=strategy, config=config, day=day, mode=mode)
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
    return decisiones
