"""Versión del código en ejecución, para comprobar que se levantaron los últimos cambios."""

import subprocess
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_CACHE = {"at": 0.0, "value": None}


def _git(*args):
    try:
        done = subprocess.run(
            ["git", "-C", str(ROOT), *args],
            capture_output=True, text=True, timeout=3, check=False,
        )
        return done.stdout.strip() if done.returncode == 0 else None
    except (OSError, subprocess.SubprocessError):
        return None


def snapshot():
    """Commit del código en disco; 'desconocida' si no hay repositorio Git."""
    commit = _git("rev-parse", "--short=8", "HEAD")
    return {
        "commit": commit or "desconocida",
        "branch": _git("rev-parse", "--abbrev-ref", "HEAD") or "desconocida",
        "date": _git("log", "-1", "--format=%cI") or None,
        "dirty": bool(_git("status", "--porcelain", "--untracked-files=no")),
    }


STARTED = snapshot()
STARTED_AT = int(time.time())


def disk():
    # Se guarda unos segundos para no ejecutar git en cada consulta.
    if _CACHE["value"] is None or time.time() - _CACHE["at"] > 5:
        _CACHE.update(at=time.time(), value=snapshot())
    return _CACHE["value"]


def info():
    """Lo que se levantó, lo que hay hoy en disco y si ya no coinciden."""
    now = disk()
    known = "desconocida" not in (STARTED["commit"], now["commit"])
    return {
        "running": {**STARTED, "startedAt": STARTED_AT},
        "disk": now,
        "restartNeeded": known and STARTED["commit"] != now["commit"],
    }
