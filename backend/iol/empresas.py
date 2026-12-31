"""Las empresas que Broker sigue con precios reales (decisión 142).

Cada cuenta tiene la suya y la cambia sin tocar la de las demás (decisión 168). Los precios se guardan una vez y sirven a todas. Empieza con las cinco de siempre. Al agregar una se comprueba en IOL que exista y opere en pesos, y se baja su último año.
La simulación tiene la suya, aparte (empresas_sim.py, decisión 156)."""

import re
import time

import sqlalchemy as sa

from .. import company_graphs, historial, listas, news, ritmo, settings
from ..store import (
    audit,
    iol_accounts,
    iol_favorites,
    transaction,
    watchlist,
)
from . import mercado
from .cliente import IolError
from .mercado import seguidas

MAXIMO = "iol.empresas_maximo"  # en Parámetros › Sistema (decisión 151). IOL no publica cuántas consultas admite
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
        _hay_lugar(c, account, simbolo)
    try:
        ficha = cli.empresa(simbolo)
        cotizacion, barras = cli.cotizacion(simbolo), mercado.pedir_historia(cli, simbolo, now.date())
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
        _hay_lugar(c, account, simbolo)
        mercado.guardar_historia(c, simbolo, barras, now.date())
        mercado.guardar(c, simbolo, muestra)
        valores, ahora = {"name": nombre, "kind": "CEDEAR" if tipo.startswith("cedear") else "Acción"}, int(time.time())
        if not c.execute(watchlist.update().where(watchlist.c.symbol == simbolo).values(**valores)).rowcount:
            c.execute(watchlist.insert().values(symbol=simbolo, active=False, position=listas.SOLO_CATALOGO, added_at=ahora, **valores))
        historial.pedir(c, simbolo)  # decisión 195: el último mes, sin demorar la pantalla
        listas.anotar(c, account, "real", simbolo, True, added_at=ahora, position=0)
        company_graphs.pedir(c, simbolo, nombre, valores["kind"])
        audit(c, account, "Empresas", f"Se agrega {simbolo} al seguimiento")


def archivar(db, account, simbolo):
    """Deja de seguirla. Se conservan sus precios y su historia, y se puede volver a seguir con `agregar`."""
    with transaction(db) as c:
        actuales = [s for s, *_ in seguidas(c, account)]
        if simbolo not in actuales:
            raise ValueError("Broker no sigue esa empresa.")
        if len(actuales) == 1:
            raise ValueError("Tiene que quedar al menos una empresa.")
        if en_cartera(c, account, simbolo):
            raise ValueError(f"Tenés {simbolo} en IOL. Se puede archivar cuando la vendas.")
        listas.anotar(c, account, "real", simbolo, False)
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
        conocidas = {r["symbol"] for activas in (True, False) for r in listas.leer(c, account, "real", activas)}
    aviso, rechazadas, afuera = "", list(opcion["rejected"]), []
    try:
        for s in cli.favoritos():
            if s in conocidas or s in rechazadas:
                continue
            with db.connect() as c:
                tope = maximo(c)
                consejo = hacer_lugar(c, account)
                lleno = len(seguidas(c, account)) >= tope
            if lleno:
                afuera.append(s)
                continue
            try:
                agregar(db, account, s, cli, now)
            except ValueError:  # un bono, otra moneda o un símbolo que no opera acá
                rechazadas.append(s)
        if afuera:
            aviso = f"Broker sigue hasta {tope} empresas y ya están completas. Quedaron sin seguir: {', '.join(afuera)}. {consejo}"
    except IolError as e:
        aviso = f"No se pudieron leer tus favoritos: {e}"
    with transaction(db) as c:
        c.execute(iol_favorites.update().where(iol_favorites.c.account_id == account, iol_favorites.c.active).values(
            checked_at=int(now.timestamp()), notice=aviso[:255], rejected=rechazadas))


def en_cartera(c, account, simbolo):
    """Si esa cuenta la tiene en IOL, según la última lectura. Una propuesta de Broker abierta no frena: sigue con sus precios hasta
    cerrarse, sin comprar más (decisión 159, `mercado.con_precio`)."""
    portafolio = c.scalar(sa.select(iol_accounts.c.portfolio).where(iol_accounts.c.account_id == account, iol_accounts.c.secret != ""))
    return any(p["symbol"] == simbolo and p["qty"] for p in (portafolio or {}).get("positions") or [])


def publico(c, account, config):
    items = [{"symbol": s, "name": n, "kind": k} for s, n, k in seguidas(c, account)]
    archivadas = [{"symbol": r["symbol"], "name": r["name"]} for r in listas.leer(c, account, "real", False)]
    favoritos = opcion_favoritos(c, account)
    return {"items": items, "favorites": bool(favoritos and favoritos["active"]), "notice": favoritos["notice"] if favoritos else "", "archived": archivadas, "max": maximo(c), "slow": ritmo.no_alcanza(config, len(items)),
            **ritmo.publico(config)}


def hacer_lugar(c, account):
    """Qué puede hacer esa cuenta con la lista llena: el máximo lo cambia solo el dueño."""
    return "Archivá una o subí el máximo en Parámetros" if news.is_admin(c, account) else "Archivá una para hacer lugar"


def _hay_lugar(c, account, simbolo):
    actuales = [s for s, *_ in seguidas(c, account)]
    if simbolo in actuales:
        raise ValueError(f"Broker ya sigue {simbolo}.")
    if len(actuales) >= (tope := maximo(c)):
        raise ValueError(f"Se siguen hasta {tope} empresas. {hacer_lugar(c, account)}.")
