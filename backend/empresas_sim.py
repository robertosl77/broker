"""Las empresas que sigue la simulación (decisión 156): se agregan y se archivan igual que en Real, sin consultar a IOL.

La lista es propia: tocarla no cambia la de Real. Como la curva es inventada, no hay nada que comprobar: se acepta cualquier símbolo
bien escrito. El precio de partida es el último cierre que Broker tenga guardado de IOL; si no tiene, uno inventado. Se fija al
agregarla, para que la curva de una simulación no cambie de un día al otro."""

import re
import time
from random import Random

import sqlalchemy as sa

from .intermediario import simulado
from .iol.empresas import CON_OLLAMA, maximo
from .store import (
    audit,
    market_daily,
    sim_active,
    sim_companies,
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


def seguidas(c):
    """[(símbolo, nombre, tipo, precio de partida)] en el formato de `scenario.ASSETS`."""
    t = sim_companies.c
    return [tuple(r) for r in c.execute(sa.select(t.symbol, t.name, t.kind, t.start).where(t.active).order_by(*_ORDEN))]


def de_simbolos(c, simbolos):
    """Las mismas filas, para los símbolos que tenía un corte, aunque hoy estén archivados."""
    t = sim_companies.c
    return [tuple(r) for r in c.execute(sa.select(t.symbol, t.name, t.kind, t.start).where(t.symbol.in_(simbolos)).order_by(*_ORDEN))]


def _hay_lugar(c, simbolo):
    actuales = [s for s, *_ in seguidas(c)]
    if simbolo in actuales:
        raise ValueError(f"Broker ya sigue {simbolo}.")
    if len(actuales) >= (tope := maximo(c)):
        raise ValueError(f"Se siguen hasta {tope} empresas. Archivá una o subí el máximo en Parámetros.")


def agregar(db, account, simbolo):
    simbolo = simbolo.strip().upper()
    if not re.fullmatch(r"[A-Z0-9.]{1,12}", simbolo):
        raise ValueError("Escribí el símbolo como figura en la bolsa, por ejemplo BMA.")
    with transaction(db) as c:
        _hay_lugar(c, simbolo)
        ahora = int(time.time())
        # una archivada vuelve con su precio de partida: su curva sigue donde estaba
        if not c.execute(sim_companies.update().where(sim_companies.c.symbol == simbolo).values(active=True, added_at=ahora)).rowcount:
            real = c.execute(sa.select(watchlist.c.name, watchlist.c.kind).where(watchlist.c.symbol == simbolo)).first()
            nombre, tipo = real or CONOCIDAS.get(simbolo) or (simbolo, "Acción")
            cierre = c.scalar(sa.select(market_daily.c.close).where(market_daily.c.symbol == simbolo).order_by(market_daily.c.day.desc()).limit(1))
            c.execute(sim_companies.insert().values(symbol=simbolo, name=nombre, kind=tipo, active=True, added_at=ahora, position=100,
                                                    start=cierre or Random("precio" + simbolo).randint(1_000, 30_000) * 100))
        audit(c, account, "Empresas", f"Se agrega {simbolo} a la simulación")


def archivar(db, account, simbolo):
    with transaction(db) as c:
        actuales = [s for s, *_ in seguidas(c)]
        if simbolo not in actuales:
            raise ValueError("Broker no sigue esa empresa.")
        if len(actuales) == 1:
            raise ValueError("Tiene que quedar al menos una empresa.")
        if en_uso(c, account, simbolo):
            raise ValueError(f"La simulación tiene {simbolo} comprada o con una orden pendiente. Se puede archivar cuando la venda o venza la orden.")
        c.execute(sim_companies.update().where(sim_companies.c.symbol == simbolo).values(active=False))
        audit(c, account, "Empresas", f"Se archiva {simbolo} en la simulación")


def en_uso(c, account, simbolo):
    """Si la simulación en curso de esa cuenta tiene un lote abierto o una orden pendiente. Las de otras cuentas no se ven en la
    pantalla y no frenan: siguen con sus precios hasta cerrar lo que tengan (decisión 159, `del_corte`)."""
    return simbolo in simulado.en_curso(c, sa.select(sim_active.c.run_id).where(sim_active.c.account_id == account))


def del_corte(c, run_id):
    """(empresas del corte, símbolos archivados entre ellas). Una archivada que esa rueda tiene comprada o con una orden pendiente
    sigue recibiendo precio para poder cerrarla; ya no se compra (decisión 159)."""
    filas = seguidas(c)
    archivadas = simulado.en_curso(c, [run_id]) - {s for s, *_ in filas} if run_id else set()
    return filas + (de_simbolos(c, archivadas) if archivadas else []), archivadas


def publico(c, es_dueno, config):
    """El mismo formato que la lista de Real."""
    items = [{"symbol": s, "name": n, "kind": k} for s, n, k, _ in seguidas(c)]
    con_ollama = "ollama" in (config.get("nivel2.interprete"), config.get("nivel3.proponente"))
    archivadas = [{"symbol": s, "name": n} for s, n in c.execute(
        sa.select(sim_companies.c.symbol, sim_companies.c.name).where(~sim_companies.c.active).order_by(sim_companies.c.symbol))]
    return {"items": items, "favorites": False, "notice": "", "archived": archivadas, "max": maximo(c), "admin": es_dueno,
            "slow": con_ollama and len(items) > CON_OLLAMA}
