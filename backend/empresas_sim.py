"""Las empresas que sigue la simulación (decisión 156): se agregan y se archivan igual que en Real, sin consultar a IOL.

Cada cuenta tiene la suya (decisión 168), y tocarla no cambia la de Real. Como la curva es inventada, no hay nada que comprobar: se acepta cualquier símbolo
bien escrito. El precio de partida es el último cierre que Broker tenga guardado de IOL; si no tiene, uno inventado. Se fija al
agregarla, para que la curva de una simulación no cambie de un día al otro."""

import re
import time
from random import Random

import sqlalchemy as sa

from . import company_graphs, historial, listas, ritmo
from .intermediario import simulado
from .iol.empresas import hacer_lugar, maximo
from .store import (
    audit,
    market_daily,
    sim_active,
    sim_companies,
    sim_runs,
    transaction,
    watchlist,
)

# solo para mostrar el nombre; las que faltan se ven con su símbolo
CONOCIDAS = {
    **{s: (n, "Acción") for s, n in (
        ("ALUA", "Aluar"), ("BBAR", "Banco BBVA Argentina"), ("BMA", "Banco Macro"), ("BYMA", "Bolsas y Mercados Argentinos"),
        ("CEPU", "Central Puerto"), ("COME", "Sociedad Comercial del Plata"), ("CRES", "Cresud"), ("IRSA", "IRSA"),
        ("LOMA", "Loma Negra"), ("METR", "MetroGAS"), ("MIRG", "Mirgor"), ("SUPV", "Grupo Supervielle"), ("TECO2", "Telecom Argentina"),
        ("TGNO4", "Transportadora de Gas del Norte"), ("TGSU2", "Transportadora de Gas del Sur"), ("TRAN", "Transener"),
        ("TXAR", "Ternium Argentina"), ("VALO", "Grupo Financiero Valores"))},
    **{s: (n, "CEDEAR") for s, n in (
        ("AMAT", "Applied Materials"), ("AMD", "AMD"), ("AMZN", "Amazon"), ("AVGO", "Broadcom"), ("BABA", "Alibaba"), ("DIS", "Disney"),
        ("GOOGL", "Alphabet"), ("INTC", "Intel"), ("JPM", "JPMorgan Chase"), ("KO", "Coca-Cola"), ("MELI", "Mercado Libre"),
        ("META", "Meta"), ("MSFT", "Microsoft"), ("NVDA", "Nvidia"), ("PBR", "Petrobras"), ("TSLA", "Tesla"), ("V", "Visa"),
        ("VIST", "Vista Energy"), ("WMT", "Walmart"))},
}
_ORDEN = (sim_companies.c.position, sim_companies.c.added_at, sim_companies.c.symbol)


def seguidas(c, account=None):
    """[(símbolo, nombre, tipo, precio de partida)] en el formato de `scenario.ASSETS`."""
    return [(r["symbol"], r["name"], r["kind"], r["start"]) for r in listas.leer(c, account, "simulation")]


def de_simbolos(c, simbolos):
    """Las mismas filas, para los símbolos que tenía un corte, aunque hoy estén archivados."""
    t = sim_companies.c
    return [tuple(r) for r in c.execute(sa.select(t.symbol, t.name, t.kind, t.start).where(t.symbol.in_(simbolos)).order_by(*_ORDEN))]


def _hay_lugar(c, account, simbolo):
    actuales = [s for s, *_ in seguidas(c, account)]
    if simbolo in actuales:
        raise ValueError(f"Broker ya sigue {simbolo}.")
    if len(actuales) >= (tope := maximo(c)):
        raise ValueError(f"Se siguen hasta {tope} empresas. {hacer_lugar(c, account)}.")


def agregar(db, account, simbolo):
    simbolo = simbolo.strip().upper()
    if not re.fullmatch(r"[A-Z0-9.]{1,12}", simbolo):
        raise ValueError("Escribí el símbolo como figura en la bolsa, por ejemplo BMA.")
    with transaction(db) as c:
        _hay_lugar(c, account, simbolo)
        ahora = int(time.time())
        # el precio de partida se fija una sola vez: si vuelve, o la agrega otra cuenta, la curva es la misma
        if not c.scalar(sa.select(sim_companies.c.symbol).where(sim_companies.c.symbol == simbolo)):
            real = c.execute(sa.select(watchlist.c.name, watchlist.c.kind).where(watchlist.c.symbol == simbolo)).first()
            nombre, tipo = real or CONOCIDAS.get(simbolo) or (simbolo, "Acción")
            cierre = c.scalar(sa.select(market_daily.c.close).where(market_daily.c.symbol == simbolo).order_by(market_daily.c.day.desc()).limit(1))
            c.execute(sim_companies.insert().values(symbol=simbolo, name=nombre, kind=tipo, active=False, added_at=ahora, position=listas.SOLO_CATALOGO,
                                                    start=cierre or Random("precio" + simbolo).randint(1_000, 30_000) * 100))
        historial.pedir(c, simbolo)  # decisión 195: el último mes, sin demorar la pantalla
        listas.anotar(c, account, "simulation", simbolo, True, added_at=ahora)
        ficha = c.execute(sa.select(sim_companies.c.name, sim_companies.c.kind).where(sim_companies.c.symbol == simbolo)).one()
        if ficha.name != simbolo:  # en la simulación se aceptan también símbolos inventados
            company_graphs.pedir(c, simbolo, ficha.name, ficha.kind)
        audit(c, account, "Empresas", f"Se agrega {simbolo} a la simulación")


def archivar(db, account, simbolo):
    with transaction(db) as c:
        actuales = [s for s, *_ in seguidas(c, account)]
        if simbolo not in actuales:
            raise ValueError("Broker no sigue esa empresa.")
        if len(actuales) == 1:
            raise ValueError("Tiene que quedar al menos una empresa.")
        if en_uso(c, account, simbolo):
            raise ValueError(f"La simulación tiene {simbolo} comprada o con una orden pendiente. Se puede archivar cuando la venda o venza la orden.")
        listas.anotar(c, account, "simulation", simbolo, False)
        audit(c, account, "Empresas", f"Se archiva {simbolo} en la simulación")


def en_uso(c, account, simbolo):
    """Si la simulación en curso de esa cuenta tiene un lote abierto o una orden pendiente. Las de otras cuentas no se ven en la
    pantalla y no frenan: siguen con sus precios hasta cerrar lo que tengan (decisión 159, `del_corte`)."""
    return simbolo in simulado.en_curso(c, sa.select(sim_active.c.run_id).where(sim_active.c.account_id == account))


def del_corte(c, run_id):
    """(empresas del corte, símbolos archivados entre ellas). Una archivada que esa rueda tiene comprada o con una orden pendiente
    sigue recibiendo precio para poder cerrarla; ya no se compra (decisión 159)."""
    filas = seguidas(c, c.scalar(sa.select(sim_runs.c.account_id).where(sim_runs.c.id == run_id)))
    archivadas = simulado.en_curso(c, [run_id]) - {s for s, *_ in filas} if run_id else set()
    return filas + (de_simbolos(c, archivadas) if archivadas else []), archivadas


def publico(c, account, config):
    """El mismo formato que la lista de Real."""
    items = [{"symbol": s, "name": n, "kind": k} for s, n, k, _ in seguidas(c, account)]
    archivadas = [{"symbol": r["symbol"], "name": r["name"]} for r in listas.leer(c, account, "simulation", False)]
    return {"items": items, "favorites": False, "notice": "", "archived": archivadas, "max": maximo(c),
            "slow": ritmo.no_alcanza(config, len(items)), **ritmo.publico(config)}
