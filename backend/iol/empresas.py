"""Las empresas que Broker sigue con precios reales (decisión 142).

Es una sola lista para toda la aplicación, porque los precios se guardan una vez y sirven a todas las cuentas. La cambia el dueño.
Empieza con las cinco de siempre. Al agregar una se comprueba en IOL que exista y opere en pesos, y se baja su último año.
La simulación con datos ficticios no la usa: sus curvas son inventadas y siguen siendo cinco."""

import re
import time

import sqlalchemy as sa

from .. import settings
from ..store import (
    audit,
    iol_favorites,
    sim_lots,
    sim_orders,
    sim_runs,
    transaction,
    watchlist,
)
from . import mercado
from .cliente import IolError
from .mercado import seguidas

MAXIMO = "iol.empresas_maximo"  # en Parámetros › Sistema (decisión 151). IOL no publica cuántas consultas admite
CON_OLLAMA = 5  # más no entran en un corte de 10 minutos (I-063)
# lo que IOL cotiza y Broker no sigue, por cómo empieza el nombre del tipo; IOL no publica la lista
OTROS_TIPOS = ("bon", "letr", "lett", "gov", "titul", "títul", "ons", "oblig", "option",
               "opc", "fci", "fondo", "fund", "cauc", "collat", "fut", "deferred", "cheq")


def maximo(c):
    return settings.get(c, MAXIMO) or settings.BY_KEY[MAXIMO][4]


def cambio_el_maximo(db):
    """Los favoritos que esperaban lugar se revisan en la próxima pasada, sin esperar los diez minutos."""
    with transaction(db) as c:
        c.execute(iol_favorites.update().where(iol_favorites.c.active).values(checked_at=0))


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
            raise ValueError(f"Broker tiene una propuesta de {simbolo} en marcha. Se puede archivar cuando la cierre o se venza.")
        c.execute(watchlist.update().where(watchlist.c.symbol == simbolo).values(active=False))
        audit(c, account, "Empresas", f"Se archiva {simbolo}")


def opcion_favoritos(c, account):
    return c.execute(sa.select(iol_favorites).where(iol_favorites.c.account_id == account)).mappings().first()


def usar_favoritos(db, account, activa):
    """Activa o apaga la opción (decisión 146). Apagarla no archiva nada."""
    with transaction(db) as c:
        valores = {"active": activa, "checked_at": 0, "notice": "", "rejected": []}
        if not c.execute(iol_favorites.update().where(iol_favorites.c.account_id == account).values(**valores)).rowcount:
            c.execute(iol_favorites.insert().values(account_id=account, **valores))
        audit(c, account, "Empresas", "Seguir los favoritos de IOL: " + ("sí" if activa else "no"))


def traer_favoritos(db, account, cli, now):
    """Suma al seguimiento los favoritos de IOL que falten, hasta el tope. Una archivada no vuelve sola y dejar de ser favorita no
    archiva. Si IOL falla queda el aviso y se intenta de nuevo en la próxima pasada."""
    with db.connect() as c:
        opcion = opcion_favoritos(c, account)
        if not opcion or not opcion["active"]:
            return
        conocidas = set(c.scalars(sa.select(watchlist.c.symbol)))
    aviso, rechazadas, afuera = "", list(opcion["rejected"]), []
    try:
        for s in cli.favoritos():
            if s in conocidas or s in rechazadas:
                continue
            with db.connect() as c:
                tope = maximo(c)
                lleno = len(seguidas(c)) >= tope
            if lleno:
                afuera.append(s)
                continue
            try:
                agregar(db, account, s, cli, now)
            except ValueError:  # un bono, otra moneda o un símbolo que no opera acá
                rechazadas.append(s)
        if afuera:
            aviso = f"Broker sigue hasta {tope} empresas y ya están completas. Quedaron sin seguir: {', '.join(afuera)}. Archivá alguna o subí el máximo en Parámetros"
    except IolError as e:
        aviso = f"No se pudieron leer tus favoritos: {e}"
    with transaction(db) as c:
        c.execute(iol_favorites.update().where(iol_favorites.c.account_id == account, iol_favorites.c.active).values(
            checked_at=int(now.timestamp()), notice=aviso[:255], rejected=rechazadas))


def en_uso(c, simbolo):
    """Si alguna cuenta tiene con precios reales un lote abierto o una orden simulada pendiente: sin precios quedarían colgados."""
    reales = sa.select(sim_runs.c.id).where(sim_runs.c.source == "iol")
    return any(c.scalar(sa.select(t.c.id).where(t.c.symbol == simbolo, t.c.run_id.in_(reales), t.c.state.in_(estados)).limit(1)) is not None
               for t, estados in ((sim_lots, ("ABIERTO", "PARCIALMENTE_VENDIDO")), (sim_orders, ("PENDIENTE", "PARCIAL"))))


def publico(c, account, es_dueno, config):
    items = [{"symbol": s, "name": n, "kind": k} for s, n, k in seguidas(c)]
    con_ollama = "ollama" in (config.get("nivel2.interprete"), config.get("nivel3.proponente"))
    archivadas = [{"symbol": s, "name": n} for s, n in c.execute(
        sa.select(watchlist.c.symbol, watchlist.c.name).where(~watchlist.c.active).order_by(watchlist.c.symbol))]
    favoritos = opcion_favoritos(c, account) if es_dueno else None
    return {"items": items, "favorites": bool(favoritos and favoritos["active"]), "notice": favoritos["notice"] if favoritos else "", "archived": archivadas, "max": maximo(c), "admin": es_dueno, "slow": con_ollama and len(items) > CON_OLLAMA}


def _hay_lugar(c, simbolo):
    actuales = [s for s, *_ in seguidas(c)]
    if simbolo in actuales:
        raise ValueError(f"Broker ya sigue {simbolo}.")
    if len(actuales) >= (tope := maximo(c)):
        raise ValueError(f"Se siguen hasta {tope} empresas. Archivá una o subí el máximo en Parámetros.")
