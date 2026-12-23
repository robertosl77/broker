"""Las empresas que sigue cada cuenta, en Real y en la simulación (decisión 168).

`watchlist` y `sim_companies` son el catálogo: nombre, tipo y precio de partida de cada símbolo, una sola vez para todas. Lo que ahí
figura con posición es además la lista de partida: la que había cuando era una sola para toda la aplicación. Una cuenta la usa tal cual
hasta que agrega o archiva algo; en ese momento se copia y desde ahí es suya."""

import sqlalchemy as sa

from .store import account_companies, sim_companies, watchlist

CATALOGO = {"real": watchlist, "simulation": sim_companies}
SOLO_CATALOGO = -1  # posición de un símbolo que agregó una cuenta: no está en la lista de partida


def _propia(c, account, modo):
    t = account_companies.c
    return account is not None and c.scalar(sa.select(t.symbol).where(t.account_id == account, t.mode == modo).limit(1)) is not None


def leer(c, account, modo, activas=True):
    """Filas del catálogo que esa cuenta sigue, o las que archivó. Sin cuenta, la lista de partida."""
    cat, t = CATALOGO[modo], account_companies
    if _propia(c, account, modo):
        q = sa.select(cat).join(t, sa.and_(t.c.symbol == cat.c.symbol, t.c.account_id == account, t.c.mode == modo))
    else:
        t = cat
        q = sa.select(cat).where(cat.c.position > SOLO_CATALOGO)
    orden = (cat.c.symbol,) if not activas else (t.c.added_at, t.c.position) if modo == "real" else (t.c.position, t.c.added_at, t.c.symbol)
    return c.execute(q.where(t.c.active if activas else ~t.c.active).order_by(*orden)).mappings().all()


def anotar(c, account, modo, simbolo, activa, **valores):
    """Sigue o archiva una empresa que ya está en el catálogo, solo para esa cuenta."""
    cat, t = CATALOGO[modo], account_companies
    if not _propia(c, account, modo):
        partida = c.execute(sa.select(cat.c.symbol, cat.c.active, cat.c.added_at, cat.c.position).where(cat.c.position > SOLO_CATALOGO)).mappings().all()
        c.execute(t.insert(), [{**r, "account_id": account, "mode": modo} for r in partida])
    if not c.execute(t.update().where(t.c.account_id == account, t.c.mode == modo, t.c.symbol == simbolo).values(active=activa, **valores)).rowcount:
        c.execute(t.insert().values(account_id=account, mode=modo, symbol=simbolo, active=activa, **{"added_at": 0, "position": 100, **valores}))
