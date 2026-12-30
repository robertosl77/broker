r"""Lleva los días anteriores de cada empresa de una PC a otra en un archivo, sin pasar por Yahoo (decisión 234).

  scripts\dias_anteriores.bat ARCHIVO                -> los carga en la base de Broker de esta PC
  .venv\Scripts\python.exe -m scripts.dias_anteriores bajar ARCHIVO AAPL NVDA ...   -> arma el archivo, en una PC que sí llega a Yahoo

Cargar no usa internet. No toca lo grabado con IOL, tus empresas, tus simulaciones ni tus parámetros, y se puede repetir. El archivo
trae precios de Yahoo: es para uso propio y no va al repositorio."""

import argparse
import gzip
import json
import time
import zlib
from datetime import datetime

import requests

from backend import historial
from backend.config import load_local_env
from backend.iol import mercado
from backend.store import connect, initialize

FORMATO = "broker-dias-anteriores-1"
CAMPOS = ("t", "open", "high", "low", "close", "volume")


def _empresa(s):
    """Las barras de cada intervalo. De los días más nuevos, también las de 2 y las de 1 minuto (decisión 268)."""
    series, falla = historial.bajar(s, datetime.now(mercado.ZONA))
    if falla:
        raise falla
    series = {f"{paso}m": filas for paso, filas in series.items()} | {"1d": historial.consultar(s, "1d", f"{mercado.ANIOS}y")}
    return {de: [[f[k] for k in CAMPOS] for f in filas] for de, filas in series.items()}


def bajar(archivo, simbolos):
    """Devuelve los símbolos que no se pudieron traer. Los demás quedan en el archivo."""
    empresas, faltan = {}, []
    for s in dict.fromkeys(simbolos):
        for espera in historial.INTENTOS:
            time.sleep(espera or historial.PAUSA)
            try:
                empresas[s] = _empresa(s)
                print(f"{s}: listo")
                break
            except historial.SinDatos as e:
                print(f"{s}: {e}")
                break
            except requests.RequestException as e:
                print(f"{s}: {historial._motivo(e)}")
        if s not in empresas:
            faltan.append(s)
    with gzip.open(archivo, "wt", encoding="utf-8") as f:
        json.dump({"formato": FORMATO, "bajado": int(time.time()), "empresas": empresas}, f, separators=(",", ":"))
    return faltan


def leer(archivo):
    try:
        with gzip.open(archivo, "rt", encoding="utf-8") as f:
            datos = json.load(f)
        if datos["formato"] != FORMATO:
            raise ValueError
        return datos["bajado"], {s: {de: [dict(zip(CAMPOS, x, strict=True)) for x in filas] for de, filas in e.items()}
                                 for s, e in datos["empresas"].items() if historial.valido(s)}
    except FileNotFoundError:
        raise SystemExit(f"No encuentro el archivo {archivo}.") from None
    except (OSError, EOFError, zlib.error, ValueError, KeyError, TypeError, AttributeError):
        raise SystemExit("Ese archivo no es de días anteriores de Broker, o se bajó incompleto.") from None


def cargar(db, archivo):
    """{símbolo: días guardados, o el motivo por el que no se cargó}."""
    bajado, empresas = leer(archivo)
    now = datetime.fromtimestamp(bajado, mercado.ZONA)  # el día en que se bajó puede estar a medias: ese no se carga
    salida = {}
    for s, e in empresas.items():
        try:
            series = {paso: e[f"{paso}m"] for paso in (5, 2, 1) if e.get(f"{paso}m")}  # los archivos viejos traen solo las de 5
            salida[s] = historial.guardar(db, s, series, lambda s=s, e=e: historial._diarias(s, e["1d"], now), now)
        except historial.SinDatos as motivo:
            salida[s] = str(motivo)
            continue
        with db.begin() as c:
            historial.anotar_carga(c, s, bajado)
    return salida


def main():
    p = argparse.ArgumentParser(description="Días anteriores de cada empresa, en un archivo.")
    p.add_argument("accion", choices=("bajar", "cargar"))
    p.add_argument("archivo")
    p.add_argument("simbolos", nargs="*", type=str.upper)
    a = p.parse_args()
    if a.accion == "bajar":
        faltan = bajar(a.archivo, a.simbolos)
        raise SystemExit(f"Sin traer: {', '.join(faltan)}." if faltan else 0)
    load_local_env()
    db = connect()
    try:
        initialize(db)
        salida = cargar(db, a.archivo)
    finally:
        db.dispose()
    for s, r in sorted(salida.items()):
        print(f"{s}: {r} días cargados" if isinstance(r, int) else f"{s}: no se cargó. {r}")
    print(f"Listo: {sum(isinstance(r, int) for r in salida.values())} de {len(salida)} empresas. Ya podés abrir Broker.")


if __name__ == "__main__":
    main()
