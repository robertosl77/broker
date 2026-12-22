"""La conexión de cada cuenta de Broker con SU cuenta de IOL (decisión 135).

Cada usuario carga su usuario y su clave; no hay una general. Se guardan cifrados en la base local, con la misma llave que las
claves de noticias, y nunca vuelven a la pantalla. Dos cuentas de Broker pueden usar la misma de IOL: cada una con su
estrategia, su rueda y sus decisiones. Se guarda la conexión solo si IOL la acepta."""

import json
import threading
import time
from datetime import timedelta

import sqlalchemy as sa
from cryptography.fernet import InvalidToken

from .. import news, settings, strategies
from ..store import audit, exclusive, iol_accounts
from .cliente import Cliente, IolError
from .conciliacion import conciliar

HISTORIA_OPERACIONES = 365  # días hacia atrás; lo comprado antes aparece como posición previa, con el costo que informa IOL
_clientes, _candado = {}, threading.Lock()


def fila(c, account):
    return c.execute(sa.select(iol_accounts).where(iol_accounts.c.account_id == account)).mappings().first()


def conectadas(c):
    return [dict(r) for r in c.execute(sa.select(iol_accounts).where(iol_accounts.c.secret != "")
                                       .order_by(iol_accounts.c.account_id)).mappings()]


def cliente(row):
    """El cliente de esa conexión. Se conserva en memoria para no pedir un acceso nuevo en cada consulta."""
    clave = (row["account_id"], row["revision"])
    with _candado:
        if clave not in _clientes:
            try:
                datos = json.loads(news.cipher().decrypt(row["secret"].encode()))
            except (OSError, ValueError, InvalidToken):
                raise IolError("CREDENCIALES", "No se pudo leer la clave guardada. Volvé a conectar tu cuenta de IOL.") from None
            for vieja in [k for k in _clientes if k[0] == row["account_id"]]:
                del _clientes[vieja]
            _clientes[clave] = Cliente(datos["usuario"], datos["clave"])
        return _clientes[clave]


def _leer(cli, hoy, config):
    desde = (hoy - timedelta(days=HISTORIA_OPERACIONES)).isoformat()
    return conciliar(cli.operaciones(desde, hoy.isoformat()), cli.tenencias(), config)


def conectar(db, account, usuario, clave, now):
    """Prueba el acceso y, si IOL lo acepta, lo guarda cifrado y trae las tenencias. Lanza IolError si no se pudo."""
    cli = Cliente(usuario, clave)
    with db.connect() as c:
        config = settings.values(c, account)
    portafolio = _leer(cli, now.date(), config)
    secreto = news.cipher(create=True).encrypt(json.dumps({"usuario": usuario, "clave": clave}).encode()).decode()
    with exclusive(db, account) as (c, _):
        previa = fila(c, account)
        valores = {"secret": secreto, "status": "ok", "detail": "", "synced_at": int(now.timestamp()), "portfolio": portafolio}
        if previa:
            c.execute(iol_accounts.update().where(iol_accounts.c.account_id == account).values(**valores, revision=previa["revision"] + 1))
        else:
            c.execute(iol_accounts.insert().values(account_id=account, paused=False, revision=1, **valores))
        audit(c, account, "IOL", "Cuenta de IOL conectada (solo lectura)")


def desconectar(db, account):
    """Borra el acceso y las tenencias. La estrategia elegida y lo ya analizado se conservan."""
    with exclusive(db, account) as (c, _):
        previa = fila(c, account)
        if previa:
            c.execute(iol_accounts.update().where(iol_accounts.c.account_id == account).values(
                secret="", status="sin_conexion", detail="", portfolio=None, synced_at=None, revision=previa["revision"] + 1))
            audit(c, account, "IOL", "Cuenta de IOL desconectada")


def configurar(db, account, estrategia=None, pausada=None):
    """`estrategia`: la de esta cuenta con precios reales; «» vuelve a la general. Rige desde el corte siguiente."""
    if estrategia and estrategia not in elegibles():
        raise ValueError("Estrategia no disponible.")
    with exclusive(db, account) as (c, _):
        if not fila(c, account):
            raise LookupError
        if estrategia is not None:
            c.execute(iol_accounts.update().where(iol_accounts.c.account_id == account).values(strategy_id=estrategia or None))
            audit(c, account, "IOL", f"Estrategia con precios reales: {estrategia or 'la general'}")
        if pausada is not None:
            c.execute(iol_accounts.update().where(iol_accounts.c.account_id == account).values(paused=pausada))
            audit(c, account, "IOL", "Análisis con precios reales " + ("en pausa" if pausada else "en marcha"))


def elegibles():
    return [s["id"] for s in strategies.available() if any(p["disponible"] for p in s["plazos"])]


def estrategia_de(c, row):
    if row and row["strategy_id"] in elegibles():
        return strategies.load(row["strategy_id"])
    return strategies.active(c)


def anotar(c, row, estado, detalle=""):
    """Cómo está la conexión, sin pisar una que el usuario acaba de cambiar."""
    c.execute(iol_accounts.update().where(iol_accounts.c.account_id == row["account_id"], iol_accounts.c.revision == row["revision"])
              .values(status=estado, detail=detalle[:255]))


def sincronizar(db, account, now):
    """Trae de IOL tenencias y operaciones y rehace los lotes (I-027). Devuelve el error de IOL, o None si salió bien.
    Se hace fuera de la transacción del corte: una demora de IOL no bloquea la base."""
    with db.connect() as c:
        row, config = fila(c, account), settings.values(c, account)
    if not row or not row["secret"]:
        return IolError("CREDENCIALES", "Conectá tu cuenta de IOL en Parámetros.")
    try:
        portafolio = _leer(cliente(row), now.date(), config)
    except IolError as e:
        with db.begin() as c:
            anotar(c, row, e.codigo, str(e))
        return e
    with db.begin() as c:
        anotar(c, row, "ok")
        c.execute(iol_accounts.update().where(iol_accounts.c.account_id == account, iol_accounts.c.revision == row["revision"])
                  .values(portfolio=portafolio, synced_at=int(time.time())))
    return None


def publico(c, account):
    """Lo que puede ver el panel: nunca el usuario ni la clave."""
    row = fila(c, account)
    general = strategies.label(strategies.active(c))[0]
    nombres = [{"id": s["id"], "nombre": s["nombre"], "autor": s["autor"]} for s in strategies.available() if s["id"] in elegibles()]
    return {"connected": bool(row and row["secret"]), "strategy": (row or {}).get("strategy_id") or "", "general": general,
            "strategies": nombres, "paused": bool(row and row["paused"]), "status": row["status"] if row else "sin_conexion",
            "detail": row["detail"] if row else "", "syncedAt": row["synced_at"] if row else None,
            "positions": ((row["portfolio"] if row else None) or {}).get("positions") or []}
