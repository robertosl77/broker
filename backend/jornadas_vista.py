"""Lectura de las jornadas guardadas; nunca mueve el reloj ni ejecuta órdenes."""
from collections import namedtuple
from datetime import date
import sqlalchemy as sa
from .store import sim_cuts


def dias(c, run_id):
    return [{"day": d, "stamp": s} for d, s in c.execute(
        sa.select(sa.func.substr(sim_cuts.c.stamp, 1, 10), sa.func.max(sim_cuts.c.stamp))
        .where(sim_cuts.c.run_id == run_id).group_by(sa.func.substr(sim_cuts.c.stamp, 1, 10))
        .order_by(sa.func.substr(sim_cuts.c.stamp, 1, 10).desc()))]


Corte = namedtuple("Corte", "stamp data")


def filtro(run_id, day):
    if date.fromisoformat(day).isoformat() != day:
        raise ValueError("Fecha inválida")
    return sa.and_(sim_cuts.c.run_id == run_id, sim_cuts.c.stamp.startswith(day + " "))


def ultimo(c, run_id, day):
    return c.execute(sa.select(sim_cuts.c.stamp, sim_cuts.c.data).where(filtro(run_id, day))
                     .order_by(sim_cuts.c.stamp.desc()).limit(1)).first()


def cortes(c, run_id, day):
    """Solo deserializa el último snapshot, no centenares de snapshots de toda la jornada."""
    stamps = c.scalars(sa.select(sim_cuts.c.stamp).where(filtro(run_id, day))
                       .order_by(sim_cuts.c.stamp.desc())).all()
    if not stamps:
        return []
    data = c.scalar(sa.select(sim_cuts.c.data).where(sim_cuts.c.run_id == run_id, sim_cuts.c.stamp == stamps[0]))
    return [Corte(stamps[0], data), *(Corte(s, None) for s in stamps[1:])]


def marcas(filas):
    """El cierre conserva las decisiones/proyecciones incluso si se compactaron los cortes."""
    if not filas:
        return []
    dia = filas[0].stamp[:10]
    data = filas[0].data
    return sorted({f.stamp for f in filas} | {
        dia + " " + x["stamp"] for campo in ("dayCuts", "dayDecisions", "dayProjections")
        for x in data.get(campo) or () if x.get("stamp") and len(x["stamp"]) == 5}, reverse=True)
