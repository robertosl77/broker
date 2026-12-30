"""La conexión de cada cuenta de Broker con SU cuenta de IOL (decisión 135).

Cada usuario carga su usuario y su clave; no hay una general. Se guardan cifrados en la base local, con la misma llave que las
claves de noticias; la clave nunca vuelve a la pantalla y el usuario solo lo ve su dueño. Dos cuentas de Broker pueden usar la
misma de IOL. La estrategia es la general, una sola para operar (I-039, decisión 138). Se guarda la conexión solo si IOL la acepta."""

import json
import threading
import time
from datetime import datetime, timedelta

import sqlalchemy as sa
from cryptography.fernet import InvalidToken

from .. import costos, news, settings, strategies
from ..store import audit, exclusive, iol_accounts
from .cliente import Cliente, IolError
from .conciliacion import conciliar, cuenta
from .mercado import ZONA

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
    operaciones, tenencias = cli.operaciones(desde, hoy.isoformat()), cli.tenencias()
    try:
        ars, aviso = cli.saldos(), ""
    except IolError as e:  # sin el saldo se puede seguir: solo se muestra
        ars, aviso = None, f"IOL no entregó tu saldo: {e}"
    return {**conciliar(operaciones, tenencias, config), **cuenta(operaciones, tenencias, ars), "notice": aviso}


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
    """Borra el acceso y las tenencias. Lo ya analizado se conserva."""
    with exclusive(db, account) as (c, _):
        previa = fila(c, account)
        if previa:
            c.execute(iol_accounts.update().where(iol_accounts.c.account_id == account).values(
                secret="", status="sin_conexion", detail="", portfolio=None, synced_at=None, revision=previa["revision"] + 1))
            audit(c, account, "IOL", "Cuenta de IOL desconectada")


def pausar(db, account, pausada):
    with exclusive(db, account) as (c, _):
        if not fila(c, account):
            raise LookupError
        c.execute(iol_accounts.update().where(iol_accounts.c.account_id == account).values(paused=pausada))
        audit(c, account, "IOL", "Análisis con precios reales " + ("en pausa" if pausada else "en marcha"))


def elegibles(simulacion=False):
    """Las estrategias que se comparan. Las que son solo para simular (decisión 285) no entran en las comparaciones de Real."""
    return [s["id"] for s in strategies.available() if any(p["disponible"] for p in s["plazos"]) and (simulacion or not s["solo_simulacion"])]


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
    ahora, previo = int(time.time()), row["portfolio"] or {}
    if portafolio["cash"] is not None:
        portafolio["cash_at"] = ahora
    else:  # IOL entregó las tenencias pero no el saldo: queda el último conocido, con su hora (decisión 147)
        portafolio.update({k: previo.get(k) for k in ("cash", "cash_t1")}, cash_at=previo.get("cash_at") or (row["synced_at"] if previo.get("cash") is not None else None))
    with db.begin() as c:
        anotar(c, row, "ok")
        c.execute(iol_accounts.update().where(iol_accounts.c.account_id == account, iol_accounts.c.revision == row["revision"])
                  .values(portfolio=portafolio, synced_at=ahora))
    return None


def _usuario(row):
    """Con qué usuario de IOL está conectada, para que lo vea su dueño. Vacío si no se puede leer."""
    try:
        return json.loads(news.cipher().decrypt(row["secret"].encode()))["usuario"]
    except (OSError, ValueError, KeyError, InvalidToken):
        return ""


def publico(c, account):
    """Lo que puede ver el panel de esa cuenta: nunca la clave."""
    row = fila(c, account)
    conectada, portafolio = bool(row and row["secret"]), (row["portfolio"] if row else None) or {}
    # decisión 250: se calcula al mirar y no al leer IOL, porque la venta de lo comprado hoy deja de estar bonificada mañana
    config, hoy = settings.values(c, account), datetime.now(ZONA).date().isoformat()
    delta = strategies.delta_minimo(strategies.active(c, account, real=True))
    posiciones = [{**p, **costos.franjas([{**x, "delta_unidad": delta} for x in p["lots"]], config, hoy),
                   "lots": [{**x, **costos.franjas([{**x, "delta_unidad": delta}], config, hoy)} for x in p["lots"]]} for p in portafolio.get("positions") or []]
    return {"connected": conectada, "user": _usuario(row) if conectada else "", "paused": bool(row and row["paused"]),
            "status": row["status"] if row else "sin_conexion", "detail": row["detail"] if row else "",
            "syncedAt": row["synced_at"] if row else None, "positions": posiciones,
            **{k: portafolio.get(k) for k in ("cash", "cash_t1", "cash_at", "value", "operations", "aside", "notice")}}
