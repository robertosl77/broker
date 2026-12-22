"""Las empresas que Broker sigue con precios reales (decisión 142).

Es una sola lista para toda la aplicación, porque los precios se guardan una vez y sirven a todas las cuentas. La cambia el dueño.
Empieza con las cinco de siempre. Al agregar una se comprueba en IOL que exista y opere en pesos, y se baja su último año.
La simulación con datos ficticios no la usa: sus curvas son inventadas y siguen siendo cinco."""

import re
import time

import sqlalchemy as sa

from ..store import audit, sim_lots, sim_orders, sim_runs, transaction, watchlist
from . import mercado
from .cliente import IolError
from .mercado import seguidas

MAXIMO = 10  # tope inicial: IOL no publica cuántas consultas admite; Broker hace una por minuto y por empresa
CON_OLLAMA = 5  # más no entran en un corte de 10 minutos (I-063)
# lo que IOL cotiza y Broker no sigue, por cómo empieza el nombre del tipo; IOL no publica la lista
OTROS_TIPOS = ("bon", "letr", "lett", "gov", "titul", "títul", "ons", "oblig", "option",
               "opc", "fci", "fondo", "fund", "cauc", "collat", "fut", "deferred", "cheq")


def agregar(db, account, simbolo, cli, now):
    """Lanza ValueError si no corresponde agregarla e IolError si IOL no respondió."""
    simbolo = simbolo.strip().upper()
    if not re.fullmatch(r"[A-Z0-9.]{1,12}", simbolo):
        raise ValueError("Escribí el símbolo como figura en IOL, por ejemplo BMA.")
    with db.connect() as c:
        _hay_lugar(c, simbolo)
    try:
        ficha = cli.empresa(simbolo)
        cotizacion, barras = cli.cotizacion(simbolo), cli.historia(simbolo, *mercado.desde_historia(now.date()))
    except IolError as e:
        if e.codigo == "NO_EXISTE":
            raise ValueError(f"IOL no encuentra {simbolo} en la bolsa de Buenos Aires.") from None
        raise
    tipo, moneda = str(ficha.get("asset_type") or "").strip().lower(), str(cotizacion.get("currency") or ficha.get("currency") or "ARS").upper()
    if tipo.startswith(OTROS_TIPOS):
        raise ValueError(f"{simbolo} no es una acción ni un CEDEAR.")
    if moneda not in ("ARS", "AR$", "$", "PESOS"):
        raise ValueError(f"{simbolo} no opera en pesos.")
    nombre = str(ficha.get("name") or simbolo).strip()[:60]
    muestra = mercado.tick(cotizacion, now) if mercado.en_horario(now) else None
    with transaction(db) as c:
        _hay_lugar(c, simbolo)
        mercado.guardar_historia(c, simbolo, barras, now.date())
        mercado.guardar(c, simbolo, muestra)
        valores = {"name": nombre, "kind": "CEDEAR" if tipo.startswith("cedear") else "Acción", "active": True, "position": 0,
                   "added_at": int(time.time())}
        if not c.execute(watchlist.update().where(watchlist.c.symbol == simbolo).values(**valores)).rowcount:
            c.execute(watchlist.insert().values(symbol=simbolo, **valores))
        audit(c, account, "Empresas", f"Se agrega {simbolo} al seguimiento")


def archivar(db, account, simbolo):
    """Deja de seguirla. Se conservan sus precios y su historia, y se puede volver a seguir con `agregar`."""
    with transaction(db) as c:
        actuales = [s for s, *_ in seguidas(c)]
        if simbolo not in actuales:
            raise ValueError("Broker no sigue esa empresa.")
        if len(actuales) == 1:
            raise ValueError("Tiene que quedar al menos una empresa.")
        if en_uso(c, simbolo):
            raise ValueError(f"Hay una compra u orden simulada de {simbolo} sin cerrar. Se puede archivar cuando se venda o se venza.")
        c.execute(watchlist.update().where(watchlist.c.symbol == simbolo).values(active=False))
        audit(c, account, "Empresas", f"Se archiva {simbolo}")


def en_uso(c, simbolo):
    """Si alguna cuenta tiene con precios reales un lote abierto o una orden simulada pendiente: sin precios quedarían colgados."""
    reales = sa.select(sim_runs.c.id).where(sim_runs.c.source == "iol")
    return any(c.scalar(sa.select(t.c.id).where(t.c.symbol == simbolo, t.c.run_id.in_(reales), t.c.state.in_(estados)).limit(1)) is not None
               for t, estados in ((sim_lots, ("ABIERTO", "PARCIALMENTE_VENDIDO")), (sim_orders, ("PENDIENTE", "PARCIAL"))))


def publico(c, es_dueno, config):
    items = [{"symbol": s, "name": n, "kind": k} for s, n, k in seguidas(c)]
    con_ollama = "ollama" in (config.get("nivel2.interprete"), config.get("nivel3.proponente"))
    archivadas = [{"symbol": s, "name": n} for s, n in c.execute(
        sa.select(watchlist.c.symbol, watchlist.c.name).where(~watchlist.c.active).order_by(watchlist.c.symbol))]
    return {"items": items, "archived": archivadas, "max": MAXIMO, "admin": es_dueno, "slow": con_ollama and len(items) > CON_OLLAMA}


def _hay_lugar(c, simbolo):
    actuales = [s for s, *_ in seguidas(c)]
    if simbolo in actuales:
        raise ValueError(f"Broker ya sigue {simbolo}.")
    if len(actuales) >= MAXIMO:
        raise ValueError(f"Por ahora se siguen hasta {MAXIMO} empresas. Archivá una para agregar otra.")
