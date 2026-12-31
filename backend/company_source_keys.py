"""Contrato reutilizable para fuentes empresariales autenticadas (I-095).
Solo proveedores registrados y activos; actualmente no hay fuentes que requieran clave.
"""
import time

import sqlalchemy as sa

from . import company_profiles, news
from .store import company_source_keys as keys, connect_insert


def provider(id):
    if not any(x["id"] == id and x["key"] is True and x["state"] == "active" for x in company_profiles.SOURCES):
        raise ValueError("Esta fuente no requiere una clave o todavía no está habilitada.")
    return id


def public(c):
    stored = {r["provider"]: r for r in c.execute(keys.select()).mappings()}
    return [{**s, "credential": {"name": stored[s["id"]]["name"], "ending": news.key_ending(stored[s["id"]]["secret"])}
            if s["id"] in stored and s["key"] is True and s["state"] == "active" else None} for s in company_profiles.SOURCES]


def save(c, id, name, secret):
    id = provider(id)
    name = " ".join(name.split())
    if not name:
        raise ValueError("Ponele un nombre a la clave.")
    if secret:
        values = {"name": name, "secret": news.cipher(create=True).encrypt(secret.encode()).decode(), "updated_at": int(time.time())}
        c.execute(connect_insert(c)(keys).values(provider=id, **values).on_conflict_do_update(index_elements=[keys.c.provider], set_=values))
    elif not c.execute(keys.update().where(keys.c.provider == id).values(name=name)).rowcount:
        raise ValueError("Pegá la clave antes de guardarla.")


def remove(c, id):
    c.execute(keys.delete().where(keys.c.provider == provider(id)))


def secret(c, id):
    """Solo para el adaptador servidor. Nunca devolver este valor desde una API."""
    token = c.scalar(sa.select(keys.c.secret).where(keys.c.provider == provider(id)))
    return news.cipher().decrypt(token.encode()).decode() if token else None
