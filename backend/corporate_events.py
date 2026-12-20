"""Verificación transversal de eventos corporativos; no altera cotizaciones."""
import hashlib
from datetime import date
from decimal import Decimal, InvalidOperation
from urllib.parse import urlsplit

import sqlalchemy as sa

from .store import news_corporate_events as registry


def _identity(event):
    factor = Decimal(str(event["factor"]))
    if not factor.is_finite() or factor <= 0:
        raise ValueError("Factor inválido")
    kind = event["kind"]
    if kind not in ("split", "reverse_split"):
        raise ValueError("Evento sin tratamiento definido")
    if (kind == "split" and factor <= 1) or (kind == "reverse_split" and factor >= 1):
        raise ValueError("Factor incompatible")
    return (event["instrument"], kind,
            date.fromisoformat(event["effectiveDate"]), factor)


def verify_event(candidate, records, authorized_sources, cutoff_ms, graph_version):
    """Contrastar con registros independientes del proveedor autorizado.

    El adaptador de cotizaciones debe suministrar registros autenticados,
    con identidad de instrumento conciliada y factor acciones nuevas/anteriores.
    No se considera fuente autorizada una respuesta del modelo de noticias.
    """
    result = dict(candidate=candidate, graphVersion=graph_version,
                  cutoff=cutoff_ms, status="pending", verification=[])
    try:
        identity = _identity(candidate)
        announcement = date.fromisoformat(candidate["announcementDate"])
        if announcement > identity[2]:
            return result
    except (KeyError, ValueError, TypeError, InvalidOperation):
        return result
    matches = []
    conflicts = []
    for record in records:
        try:
            if (record["provider"] not in authorized_sources
                    or record["observedAt"] > cutoff_ms
                    or record["instrument"] != identity[0]
                    or record["kind"] != identity[1]
                    or date.fromisoformat(record["effectiveDate"]) != identity[2]
                    or urlsplit(record["url"]).scheme != "https"
                    or not urlsplit(record["url"]).hostname):
                continue
            if (_identity(record) == identity
                    and date.fromisoformat(record["announcementDate"]) == announcement
                    and record["status"] == "confirmed"):
                matches.append(record)
            else:
                conflicts.append(record)
        except (KeyError, ValueError, TypeError, InvalidOperation):
            continue
    result["verification"] = matches + conflicts
    if conflicts:
        result["status"] = "conflict"
    elif matches:
        result["status"] = "verified"
    return result


def adjustment_factor(verification, series_adjusted, cut_day):
    """Entregar factor solo para eventos efectivos y series no ajustadas."""
    if verification["status"] != "verified" or series_adjusted is not False:
        return None
    _, _, effective, factor = _identity(verification["candidate"])
    if effective > cut_day:
        return None
    return Decimal(1) / factor


def event_identity(event):
    """Identidad estable del evento: instrumento, tipo, fechas y factor."""
    instrument, kind, effective, factor = _identity(event)
    announced = date.fromisoformat(event["announcementDate"])
    key = f"{instrument}|{kind}|{announced}|{effective}|{factor.normalize()}"
    return hashlib.sha256(key.encode()).hexdigest()[:40]


def _latest(c, account, cut_ms=None):
    query = registry.select().where(registry.c.account_id == account)
    if cut_ms is not None:
        query = query.where(registry.c.at <= cut_ms)
    latest = {}
    for row in c.execute(query.order_by(registry.c.identity, registry.c.seq)).mappings():
        latest[row["identity"]] = dict(row)
    return list(latest.values())


def register_candidates(c, account, candidates, graph_version, at, catalog):
    """Alta idempotente de candidatos del grafo; nunca los da por verificados.

    catalog: símbolos del catálogo de prueba. Un instrumento fuera del catálogo
    queda 'unresolved': visible pero sin posibilidad de verificarse ni ajustar series.
    Invocar dentro de la transacción que incorpora la versión del grafo.
    """
    known = {row["identity"] for row in _latest(c, account)}
    created = 0
    for event in candidates or []:
        try:
            symbol = str(event["instrument"]).strip().upper()
            event = {**event, "instrument": symbol}
            identity = event_identity(event)
        except (KeyError, ValueError, TypeError, InvalidOperation):
            continue
        if identity in known:
            continue
        known.add(identity)
        c.execute(registry.insert().values(
            account_id=account, identity=identity, seq=1, at=at,
            status="pending" if symbol in catalog else "unresolved",
            instrument=symbol, kind=event["kind"], factor=str(event["factor"]),
            announcement_date=event["announcementDate"],
            effective_date=event["effectiveDate"], graph_version=graph_version,
            verification=None, sources=event.get("sources", []),
        ))
        created += 1
    return created


def record_status(c, account, row, status, verification, graph_version, at):
    """Anexar un cambio de estado sin modificar las filas anteriores."""
    if status == row["status"] and verification == row["verification"]:
        return False
    c.execute(registry.insert().values(
        account_id=account, identity=row["identity"], seq=row["seq"] + 1, at=at,
        status=status, instrument=row["instrument"], kind=row["kind"],
        factor=row["factor"], announcement_date=row["announcement_date"],
        effective_date=row["effective_date"], graph_version=graph_version,
        verification=verification, sources=row["sources"],
    ))
    return True


def verify_registry(db, account, records_for, authorized_sources, now_ms, graph_version):
    """Contrastar los eventos no verificados con registros independientes.

    records_for(instrumento) lo suministra el adaptador autenticado de cotizaciones;
    mientras no exista (None) todo queda pendiente. Nunca se usa el modelo de noticias.
    """
    if records_for is None:
        return 0
    changed = 0
    with db.begin() as c:
        for row in _latest(c, account):
            if row["status"] in ("verified", "unresolved"):
                continue
            candidate = dict(
                instrument=row["instrument"], kind=row["kind"], factor=row["factor"],
                announcementDate=row["announcement_date"],
                effectiveDate=row["effective_date"])
            result = verify_event(candidate, records_for(row["instrument"]) or [],
                                  authorized_sources, now_ms, graph_version)
            changed += record_status(c, account, row, result["status"],
                                     result["verification"], graph_version, now_ms)
    return changed


def events_at(c, account, instrument, cut_ms, cut_day):
    """Estado de cada evento del instrumento conocido al corte, sin conocimiento futuro."""
    result = []
    for row in _latest(c, account, cut_ms):
        if row["instrument"] != instrument:
            continue
        effective = date.fromisoformat(row["effective_date"])
        result.append(dict(
            identity=row["identity"], kind=row["kind"], factor=row["factor"],
            announcementDate=row["announcement_date"], effectiveDate=row["effective_date"],
            status=row["status"], graphVersion=row["graph_version"],
            affectsSeries=effective <= cut_day))
    return sorted(result, key=lambda e: (e["effectiveDate"], e["identity"]))


def normalizer_input(c, account, instrument, cut_ms, cut_day):
    """Eventos verificados utilizables y faltantes que impiden dar la curva por normalizada."""
    events = events_at(c, account, instrument, cut_ms, cut_day)
    return dict(
        verified=[e for e in events if e["status"] == "verified"],
        unverified=[e for e in events if e["status"] != "verified"],
        curveVerified=not any(e["status"] != "verified" and e["affectsSeries"]
                              for e in events),
    )
