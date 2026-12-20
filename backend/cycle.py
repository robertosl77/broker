"""Ciclo de un corte (nivel 4 del recorrido de punta a punta, decisión 59).

Ventas primero y compras después. Por cada instrumento e intención pide la proyección al nivel 2, que
a su vez pide las técnicas al nivel 1; todo queda en el log central. Si el nivel 2 falla (Ollama o salida
inválida) el ciclo se interrumpe y no se procesa nada más en ese corte (I-040). El nivel 3 se suma acá."""

from . import central_log as log
from .nivel2.proyector import proyectar
from .simulation_inputs import ZONA, datos_nivel1


def run_cut(c, account_id, stamp, snapshot, strategy, mode="simulacion"):
    day, clock = stamp.split()
    corte = f"{day}T{clock}:00{ZONA}"
    assets = snapshot["assets"]
    pasos = [("VENTA", a) for a in assets if a.get("lots")] + [("COMPRA", a) for a in assets]
    datos = {a["symbol"]: datos_nivel1(a, stamp) for a in assets}
    proyecciones = []
    for intencion, asset in pasos:
        solicitud = {"intencion": intencion, "horizonte": "INTRADIA", "corte": corte,
                     "instrumento": {"simbolo": asset["symbol"], "moneda": "ARS"},
                     "datos": datos[asset["symbol"]], "estrategia": strategy}
        respuesta = proyectar(c, account_id, solicitud, day=day, mode=mode)
        proyecciones.append(respuesta)
        if respuesta["estado"] == "ERROR":
            from .strategies import label
            name, version = label(strategy)
            log.record(c, account_id, day=day, mode=mode, level="4", component="nivel4", cut=corte,
                       kind=log.INCIDENCIA, result="INTERRUMPIDO", code="CICLO_INTERRUMPIDO",
                       severity="CRITICA", origin_id=respuesta["incidencia_id"], symbol=asset["symbol"],
                       reason=f"Se interrumpió el corte: falló el nivel 2 en {intencion} de {asset['symbol']}.",
                       strategy=name, strategy_version=version,
                       detail={"pendientes": [f"{i} {a['symbol']}" for i, a in pasos[len(proyecciones):]]})
            break
    return proyecciones
