"""Verificación transversal de eventos corporativos; no altera cotizaciones."""
from datetime import date
from decimal import Decimal, InvalidOperation
from urllib.parse import urlsplit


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
