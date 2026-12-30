"""Lanzador local del panel, la API y el motor de demostración."""

import asyncio
import os
import socket
import sys
from pathlib import Path

import uvicorn

from backend.api import create_app
from backend.config import ORIGEN, load_local_env, puerto_local
from backend.store import connect, initialize


def puerto_ocupado(puerto):
    """Otro programa ya atiende en localhost. En Windows los dos podrían quedar
    abiertos en el mismo puerto sin ningún error, por eso se pregunta antes."""
    try:
        with socket.create_connection(("localhost", puerto), timeout=1):
            return True
    except OSError:
        return False


async def supervise(server):
    # Esperar el enlace real al puerto antes de iniciar un segundo proceso.
    while not server.started:
        await asyncio.sleep(0.1)
    if server.should_exit:
        return
    worker = await asyncio.create_subprocess_exec(
        sys.executable, "-m", "backend.worker"
    )
    try:
        print(
            f"Panel y API en http://localhost:{server.config.port}. Ctrl+C para detener todo.",
            flush=True,
        )
        await worker.wait()
        if not server.should_exit:
            raise RuntimeError("El motor se detuvo inesperadamente.")
    finally:
        if worker.returncode is None:
            try:
                worker.terminate()
                await asyncio.wait_for(worker.wait(), timeout=5)
            except ProcessLookupError:
                pass
            except TimeoutError:
                worker.kill()
                await worker.wait()


async def main():
    load_local_env()
    root = Path(__file__).resolve().parents[1]
    if not (root / "frontend" / "dist" / "index.html").is_file():
        raise SystemExit("Falta el panel compilado. Consulte scripts/AYUDA.txt.")
    try:
        puerto = puerto_local(os.getenv("BROKER_ORIGIN", ORIGEN))
    except ValueError as e:
        raise SystemExit(f"{e}. Revisá el archivo .env.") from e
    if puerto_ocupado(puerto):
        raise SystemExit(
            f"El puerto {puerto} ya está en uso: puede ser Broker, abierto en otra "
            "ventana, u otro programa. Si es otro programa, en scripts/AYUDA.txt "
            "está «CAMBIAR EL PUERTO DE BROKER»."
        )
    db = connect()
    try:
        initialize(db)
    finally:
        db.dispose()
    server = uvicorn.Server(
        uvicorn.Config(
            create_app(),
            host="127.0.0.1",
            port=puerto,
            proxy_headers=False,
        )
    )
    worker_task = asyncio.create_task(supervise(server))
    worker_task.add_done_callback(lambda _: setattr(server, "should_exit", True))
    try:
        await server.serve()
        if not server.started:
            raise SystemExit("No se pudo iniciar la API.")
    finally:
        worker_task.cancel()
        await asyncio.gather(worker_task, return_exceptions=True)
        if not worker_task.cancelled():
            worker_task.result()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
