"""Duración de la sesión web, independiente de los parámetros de operación."""
import sqlalchemy as sa

from .store import account_settings, audit, sessions

KEY = "acceso.duracion_sesion_horas"
DEFAULT_LOCAL_HOURS = 24
REMOTE_HOURS = 1
MIN_HOURS = 1
MAX_HOURS = 168


def valid(value):
    return type(value) is int and MIN_HOURS <= value <= MAX_HOURS


def saved_hours(c, account_id):
    return c.scalar(sa.select(account_settings.c.value).where(
        account_settings.c.account_id == account_id, account_settings.c.key == KEY))


def hours(c, account_id, local):
    if not local:
        return REMOTE_HOURS
    saved = saved_hours(c, account_id)
    return saved if valid(saved) else DEFAULT_LOCAL_HOURS


def item(c, account_id):
    saved = saved_hours(c, account_id)
    return {
        "key": KEY, "label": "Duración de la sesión", "unit": "horas",
        "type": f"range:{MIN_HOURS}:{MAX_HOURS}", "scope": "usuario",
        "value": saved if valid(saved) else DEFAULT_LOCAL_HOURS,
        "default": DEFAULT_LOCAL_HOURS, "confirmed": valid(saved),
        "help": (
            f"Solo en desarrollo local. De {MIN_HOURS} a {MAX_HOURS} horas reales "
            "(hasta 7 días), contadas desde el ingreso o desde que guardás este valor. "
            "Se mantiene aunque cierres el navegador o suspendas la PC, mientras no venza. "
            "Cerrar sesión la invalida enseguida. No cambia el motor ni la conexión con IOL. "
            "Elegí un plazo más corto si otras personas usan esta PC."
        ),
    }


def change(c, account_id, digest, value, now):
    """Cambiar la preferencia y la sesión vigente atómicamente; jamás revivir una vencida."""
    if not valid(value):
        raise ValueError(f"Elegí un número entero de horas entre {MIN_HOURS} y {MAX_HOURS}.")
    seconds = value * 3600
    changed = c.execute(sessions.update().where(
        sessions.c.account_id == account_id, sessions.c.digest == digest,
        sessions.c.expires > now).values(expires=now + seconds)).rowcount
    if not changed:
        raise PermissionError
    existing = c.execute(account_settings.update().where(
        account_settings.c.account_id == account_id, account_settings.c.key == KEY
    ).values(value=value, updated_at=now * 1000)).rowcount
    if not existing:
        c.execute(account_settings.insert().values(
            account_id=account_id, key=KEY, value=value, updated_at=now * 1000))
    audit(c, account_id, "Acceso", f"Duración de sesión configurada: {value} h")
    return seconds
