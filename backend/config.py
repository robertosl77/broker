"""Configuración privada local, compartida por la API y el motor."""

from pathlib import Path

from dotenv import load_dotenv


def load_local_env():
    load_dotenv(Path(__file__).resolve().parents[1] / ".env", override=False)
