"""Ciclo de un corte (nivel 4 del recorrido de punta a punta, decisión 59).

Hoy: ejecuta el nivel 1 de la estrategia vigente sobre cada instrumento y deja todo en el log central.
Nivel 2, 3 y decisiones se suman acá a medida que existan."""

import sqlalchemy as sa

from . import central_log as log
from .nivel1.ejecutor import ejecutar_estrategia
from .nivel1.registro import registrada
from .simulation_inputs import ZONA, datos_nivel1
from .store import central_log
from .strategies import label as label_of


def _ya_avisada(c, account_id, day, technique):
    return c.scalar(
        sa.select(central_log.c.id).where(
            central_log.c.account_id == account_id, central_log.c.day == day,
            central_log.c.technique == technique, central_log.c.code == "TECNICA_NO_REGISTRADA",
            central_log.c.kind == log.INCIDENCIA,
        ).limit(1)
    ) is not None


def run_cut(c, account_id, stamp, snapshot, strategy, mode="simulacion"):
    day, clock = stamp.split()
    corte = f"{day}T{clock}:00{ZONA}"
    name, version = label_of(strategy)
    for asset in snapshot["assets"]:
        results = ejecutar_estrategia(
            strategy, corte, {"simbolo": asset["symbol"], "moneda": "ARS"}, datos_nivel1(asset, stamp)
        )
        # Una técnica declarada que aún no existe se avisa una vez por jornada, no en cada corte e instrumento.
        results = [
            r for r in results
            if registrada(r["tecnica"]) or not _ya_avisada(c, account_id, day, r["tecnica"])
        ]
        log.record_level1(c, account_id, results, day=day, mode=mode, cut=corte,
                          strategy=name, strategy_version=version)
