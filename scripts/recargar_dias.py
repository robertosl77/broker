r"""Vuelve a cargar los días pasados de cada empresa con el detalle más fino que dé Yahoo (decisión 268).

  scripts\recargar_dias.bat              -> todas las empresas que se siguen, en Real o en Simulación
  scripts\recargar_dias.bat GGAL CSCO    -> solo esas

Va con Broker cerrado. Primero prueba que Yahoo responda y hace una copia de la base; si algo de eso falla, no cambia nada. Lo grabado
con IOL no se toca: Yahoo solo completa los tramos que le faltan. Un día se reemplaza recién cuando el nuevo ya se bajó, y los que Yahoo
ya no da quedan como están. Se puede repetir: pide solo lo que falta."""

import argparse
import shutil
import socket
import sqlite3
import time
from collections import Counter
from contextlib import closing
from datetime import datetime
from pathlib import Path

import requests
import sqlalchemy as sa

from backend import historial
from backend.config import load_local_env, puerto_local
from backend.iol import mercado
from backend.store import connect, imported_days, initialize, market_ticks

ESPERAS = (0, 5, 20, 60)  # segundos antes de cada intento con una empresa: Yahoo a veces pide ir más despacio


def abierto():
    """Si Broker está en marcha en esta PC."""
    with socket.socket() as s:
        s.settimeout(1)
        return s.connect_ex(("127.0.0.1", puerto_local())) == 0


def copiar(db):
    """Una copia completa de la base, al lado de la original. Devuelve su ruta."""
    if db.dialect.name != "sqlite":
        raise SystemExit("La base no es la de fábrica (SQLite) y no sé copiarla. Hacé la copia vos y repetí con --sin-copia.")
    origen = Path(db.url.database)
    destino = origen.with_name(f"{origen.stem}-antes-de-recargar-{datetime.now():%Y%m%d-%H%M%S}.db")
    if shutil.disk_usage(origen.parent).free < 2 * origen.stat().st_size:
        raise SystemExit("No hay lugar en el disco para la copia de seguridad. No se cambió nada.")
    with closing(sqlite3.connect(origen)) as de, closing(sqlite3.connect(destino)) as a:
        de.backup(a)
    return destino


def estado(db, simbolo):
    """{día: "IOL", "IOL y Yahoo" o cada cuántos minutos} de lo que hay guardado de esa empresa."""
    i, t = imported_days.c, market_ticks.c
    with db.connect() as c:
        traidos = {r.day: r for r in c.execute(sa.select(i.day, i.step, i.bars).where(i.symbol == simbolo))}
        propios = dict(c.execute(sa.select(t.day, sa.func.count(sa.distinct(mercado.barra(t.second)))).where(t.symbol == simbolo).group_by(t.day)).all())
        juntas = historial.barras_por_dia(c, [simbolo])
    return {d: r.step for d, r in traidos.items()} | {d: "IOL y Yahoo" if juntas[simbolo, d] > n else "IOL" for d, n in propios.items()}


def una(db, simbolo):
    """None si quedó cargada, o el motivo. Lo que llegó antes de una falla queda guardado."""
    motivo = historial.NO_RESPONDE
    for espera in ESPERAS:
        time.sleep(espera)
        try:
            historial.traer(db, simbolo, datetime.now(mercado.ZONA))
            return None
        except historial.SinDatos as e:
            return str(e)
        except requests.RequestException as e:
            motivo = f"Yahoo dejó de responder ({historial._motivo(e)})"
    return motivo


def texto(dias):
    cuenta = Counter(dias.values())
    partes = [f"{cuenta[p]} cada {p} min" for p in (1, 2, 5) if cuenta[p]]
    partes += [f"{cuenta['IOL']} grabados por Broker"] if cuenta["IOL"] else []
    partes += [f"{cuenta['IOL y Yahoo']} grabados por Broker y completados"] if cuenta["IOL y Yahoo"] else []
    return ", ".join(partes) or "sin días"


def recargar(db, simbolos=(), copia=True):
    """{símbolo: motivo} de las que no se pudieron cargar. Lanza SystemExit, sin haber cambiado nada, si Yahoo no responde."""
    with db.connect() as c:
        simbolos = list(dict.fromkeys(simbolos)) or sorted(historial.seguidas(c))
    if not simbolos:
        raise SystemExit("No hay empresas en seguimiento.")
    try:
        historial.consultar(simbolos[0], "1d", "5d")
    except historial.SinDatos:
        pass  # contestó: el problema es de esa empresa
    except requests.RequestException as e:
        raise SystemExit(f"Yahoo no responde desde esta PC ({historial._motivo(e)}). No se cambió nada.") from None
    if copia:
        print(f"Copia de seguridad: {copiar(db)}", flush=True)
    fallas = {}
    for n, s in enumerate(simbolos, 1):
        falla = una(db, s)
        if falla:
            fallas[s] = falla
        print(f"[{n}/{len(simbolos)}] {s}: {texto(estado(db, s))}{f'. FALTÓ: {falla}' if falla else ''}", flush=True)
        time.sleep(historial.PAUSA)
    return fallas


def main():
    p = argparse.ArgumentParser(description="Recarga los días pasados con el detalle más fino que dé Yahoo.")
    p.add_argument("simbolos", nargs="*", type=str.upper)
    p.add_argument("--sin-copia", action="store_true", help="no hace la copia de seguridad de la base")
    a = p.parse_args()
    load_local_env()
    if abierto():
        raise SystemExit("Broker está abierto. Cerralo y volvé a ejecutar. No se cambió nada.")
    db = connect()
    try:
        initialize(db)
        fallas = recargar(db, a.simbolos, not a.sin_copia)
    finally:
        db.dispose()
    if fallas:
        raise SystemExit(f"Quedaron incompletas: {', '.join(fallas)}. Lo que ya estaba sigue igual. Ejecutalo de nuevo más tarde: pide solo lo que falta.")
    print("Listo. Ya podés abrir Broker.")


if __name__ == "__main__":
    main()
