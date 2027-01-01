"""Prioridad cooperativa de un ingreso verificado frente a escrituras simuladas.

SQLite solo tiene un escritor. La señal vive fuera de la base ocupada y es
visible desde la API, el motor y sus subprocesos. No es una autorización ni un
bloqueo de la base: nunca cancela una transacción que ya empezó.
"""
import logging
import time
import uuid
from contextlib import contextmanager
from pathlib import Path

logger = logging.getLogger(__name__)
# Una solicitud de acceso dura como máximo unos segundos después de verificar
# Google. La caducidad evita que una API terminada abruptamente deje frenado al motor.
MAX_AGE = 30
POLL = .05


def directory(db):
    if db.dialect.name != "sqlite":
        return None
    name = db.url.database
    if not name or name == ":memory:" or db.url.query.get("mode") == "memory" or name.startswith("file:"):
        return None
    path = Path(name).resolve()
    return path.with_name(path.name + ".broker-login-wait")


@contextmanager
def request(db):
    """Señalar únicamente después de verificar la identidad. No guarda datos del usuario."""
    marker = None
    try:
        try:
            folder = directory(db)
            if folder is not None:
                folder.mkdir(exist_ok=True)
                marker = folder / (uuid.uuid4().hex + ".wait")
                marker.touch(exist_ok=False)
        except OSError:
            # El ingreso mantiene su timeout aun si no se pudo señalar la prioridad.
            logger.warning("Acceso: no se pudo señalizar la prioridad de escritura.")
            marker = None
        yield
    finally:
        if marker is not None:
            try:
                marker.unlink(missing_ok=True)
            except OSError:
                logger.warning("Acceso: la señal de escritura caducará automáticamente.")


def waiting(db):
    try:
        folder = directory(db)
        if folder is None or not folder.is_dir():
            return False
        now = time.time()
        active = False
        for marker in folder.glob("*.wait"):
            try:
                age = now - marker.stat().st_mtime
                if -MAX_AGE <= age < MAX_AGE:
                    active = True
                else:
                    marker.unlink(missing_ok=True)
            except OSError:
                # Otro proceso puede haber retirado la señal entre ambas operaciones.
                continue
        return active
    except OSError:
        return False


@contextmanager
def comparison_transaction(db):
    """Ceder antes de escribir (también si la solicitud llegó mientras esperábamos SQLite).

    Nunca dormir dentro de una transacción; el comparador conserva lo pendiente.
    PostgreSQL y bases en memoria no necesitan este protocolo.
    """
    from .store import transaction

    # PostgreSQL y bases en memoria no compiten por el archivo principal.
    if directory(db) is None:
        with db.begin() as c:
            yield c
        return
    while True:
        while waiting(db):
            time.sleep(POLL)
        with transaction(db) as c:
            if waiting(db):
                continue
            yield c
            return
