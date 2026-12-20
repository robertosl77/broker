"""Lanzador local del panel, la API y el motor de demostración."""

import asyncio
import os
import sys
from pathlib import Path

import uvicorn

from backend.api import create_app, create_setup_code
from backend.config import load_local_env
from backend.store import connect, initialize


async def supervise(server, setup_code):
    # Esperar el enlace real al puerto antes de iniciar un segundo proceso.
    while not server.started:
        await asyncio.sleep(0.1)
    if server.should_exit:
        return
    if setup_code:
        print(
            "Configuración inicial de Google. Código de alta (válido 15 minutos):",
            flush=True,
        )
        print(setup_code, flush=True)
        print("Introducilo en http://localhost:8000. No lo compartas.", flush=True)
    worker = await asyncio.create_subprocess_exec(
        sys.executable, "-m", "backend.worker"
    )
    try:
        print(
            "Panel y API en http://localhost:8000. Ctrl+C para detener todo.",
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
    if (
        os.getenv("BROKER_ORIGIN", "http://localhost:8000").rstrip("/")
        != "http://localhost:8000"
    ):
        raise SystemExit(
            "Este lanzador local requiere BROKER_ORIGIN=http://localhost:8000"
        )
    db = connect()
    try:
        initialize(db)
        setup_code = create_setup_code(db)
    finally:
        db.dispose()
    server = uvicorn.Server(
        uvicorn.Config(
            create_app(setup_code=setup_code),
            host="127.0.0.1",
            port=8000,
            proxy_headers=False,
        )
    )
    worker_task = asyncio.create_task(supervise(server, setup_code))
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
