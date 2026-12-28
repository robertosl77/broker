"""Configuración privada local, compartida por la API y el motor."""

from pathlib import Path
from urllib.parse import urlsplit

from dotenv import load_dotenv

ORIGEN = "http://localhost:8000"


def puerto_local(origen=None):
    """Puerto de una dirección local http://localhost:PUERTO (decisión 178)."""
    try:
        url = urlsplit((origen or ORIGEN).rstrip("/"))
        puerto = url.port
    except ValueError:
        puerto = None
    if not puerto or puerto < 1024 or url.geturl() != f"http://localhost:{puerto}":
        raise ValueError(
            "BROKER_ORIGIN debe ser http://localhost: seguido de un puerto entre 1024 y 65535"
        )
    return puerto


def load_local_env():
    load_dotenv(Path(__file__).resolve().parents[1] / ".env", override=False)
