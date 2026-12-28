"""Cada operación del mercado, en el momento en que ocurre (decisión 174).

IOL transmite las operaciones por WebSocket (https://developers.iolinversiones.com/docs/websocket): gratis, con el mismo usuario, un
mensaje por operación y hasta 50 empresas por conexión. Broker las guarda todas. Solo lee: por esta conexión manda el acceso, la
lista de empresas y un aviso de que sigue ahí; no existe forma de enviar una orden.

En modo Online la cotización por minuto (`jornada.recolectar`) sigue como respaldo. Al guardarla se le agregan el mínimo y el máximo
de lo operado desde la anterior. En los modos periódicos la conexión de transmisión no se usa; consultan según la frecuencia elegida."""

import json
import logging
import queue
import threading
import time
from datetime import datetime

import sqlalchemy as sa

from .. import central_log as log
from .. import settings
from ..store import market_trades
from . import cuentas, mercado, ritmo_datos
from .cliente import PLAZO, IolError

logger = logging.getLogger(__name__)
DIRECCION = "wss://stream-marketdata.invertironline.com"
POR_CONEXION = 50  # empresas: máximo de IOL
AVISO_CADA = 15  # segundos: sin ese aviso IOL corta
REVISAR_CADA = 20  # segundos: si cambiaron las empresas o la cuenta, se conecta de nuevo
ESPERAS = (5, 15, 60, 300)  # segundos entre un intento fallido y el siguiente
RECIENTE = 180  # segundos sin ninguna operación, de ninguna empresa, para no decir que llegan en vivo


def operacion(mensaje, hoy):
    """Un mensaje de IOL como fila a guardar, o None si no es una operación de hoy en Buenos Aires y al plazo que usa Broker."""
    m = mensaje.get("msg") if isinstance(mensaje, dict) and mensaje.get("type") == "T" else None
    if not isinstance(m, dict) or m.get("M") != "BCBA" or m.get("T") != PLAZO or not isinstance(m.get("S"), str):
        return None
    precio, volumen, t = mercado._centavos(m.get("P")), m.get("TS"), mercado.momento(m.get("D"))
    if precio is None or t is None or t.date() != hoy or isinstance(volumen, bool) or not isinstance(volumen, (int, float)) or volumen <= 0:
        return None
    return {"symbol": m["S"].strip().upper(), "day": hoy.isoformat(), "volume": int(volumen), "second": mercado.segundo(t), "price": precio}


class Corte(Exception):
    """IOL contestó un error o cerró. `codigo` es el que mandó, si mandó alguno."""

    def __init__(self, codigo, texto):
        super().__init__(texto)
        self.codigo = codigo


def escuchar(ws, token, simbolos, recibir, sigue, reloj=time.monotonic):
    """Se identifica, pide las operaciones de esas empresas y entrega cada una a `recibir` hasta que `sigue()` diga que no."""
    import websocket
    ws.send(json.dumps({"action": "auth_token", "token": token}))
    time.sleep(1)  # que termine de identificarse; IOL no documenta qué contesta
    ws.send(json.dumps({"action": "subscribe", "trades": [f"{s}|BCBA|{PLAZO}" for s in simbolos], "quotes": [], "order_book": []}))
    ws.settimeout(1)
    aviso = revision = reloj()
    while True:
        if reloj() - aviso >= AVISO_CADA:
            ws.send(json.dumps({"action": "ping"}))
            aviso = reloj()
        if reloj() - revision >= REVISAR_CADA:
            if not sigue():
                return
            revision = reloj()
        try:
            texto = ws.recv()
        except websocket.WebSocketTimeoutException:
            continue
        if not texto:
            raise Corte(None, "IOL cerró la transmisión.")
        try:
            mensaje = json.loads(texto)
        except ValueError:
            continue
        if isinstance(mensaje, dict) and mensaje.get("type") == "Error":
            raise Corte(mensaje.get("code"), f"IOL rechazó la transmisión en vivo ({mensaje.get('code')}: {str(mensaje.get('msg'))[:80]}).")
        fila = operacion(mensaje, datetime.now(mercado.ZONA).date())
        if fila:
            recibir(fila)


def guardar(c, filas):
    """La cantidad acumulada del día identifica cada operación: si IOL repite una, no se guarda dos veces."""
    if filas:
        mercado._insertar(c, market_trades, filas)


def _que_seguir(db):
    """(cuenta, empresas) que corresponde escuchar ahora, o (None, ())."""
    if not mercado.en_horario(datetime.now(mercado.ZONA)):
        return None, ()
    with db.connect() as c:
        if not ritmo_datos.usa_stream(settings.get(c, ritmo_datos.CLAVE)):
            return None, ()
        filas, simbolos = cuentas.conectadas(c), mercado.con_precio(c)
    row = next((r for r in filas if r["status"] in ("ok", "sin_probar")), None)
    return (row, tuple(sorted(simbolos))) if row and simbolos else (None, ())


def _identidad(row, simbolos):
    return (row["account_id"], row["revision"], simbolos) if row else None


def _anotar(db, row, texto):
    """Una vez por día y por motivo: el precio por minuto sigue llegando, así que no frena nada."""
    dia = datetime.now(mercado.ZONA).date().isoformat()
    t = log.central_log.c
    with db.begin() as c:
        if not c.scalar(sa.select(t.id).where(t.account_id == row["account_id"], t.day == dia, t.code == "IOL_VIVO", t.reason == texto[:255]).limit(1)):
            log.record(c, row["account_id"], day=dia, mode="real", level="4", component="iol", kind=log.INCIDENCIA, result="PARCIAL",
                       code="IOL_VIVO", severity="ADVERTENCIA", reason=texto)


def _una_conexion(db, row, simbolos, cola, forzar):
    import websocket
    tanda = simbolos[:POR_CONEXION]  # el máximo de Broker por cuenta es 50 (decisión 151); lo que no entra sigue con un precio por minuto
    ws = websocket.create_connection(DIRECCION, timeout=15)
    try:
        escuchar(ws, cuentas.cliente(row)._acceso(forzar=forzar), tanda, cola.put,
                 lambda: _identidad(*_que_seguir(db)) == _identidad(row, simbolos))
    finally:
        ws.close()


def _conectar_siempre(db, cola):
    fallas, forzar = 0, False
    while True:
        row, inicio = None, time.monotonic()
        try:
            row, simbolos = _que_seguir(db)
            if not row:
                fallas = 0
                time.sleep(REVISAR_CADA)
                continue
            _una_conexion(db, row, simbolos, cola, forzar)
            fallas, forzar = 0, False
            continue
        except Exception as exc:  # noqa: BLE001 - sin la transmisión sigue el precio por minuto
            forzar = isinstance(exc, Corte) and exc.codigo == 401  # el acceso venció: se pide otro
            texto = str(exc) if isinstance(exc, (Corte, IolError)) else f"No se pudo abrir la transmisión en vivo de IOL ({type(exc).__name__})."
            logger.warning("IOL en vivo: %s", texto)
            if time.monotonic() - inicio > 300:  # venía andando: no es una falla seguida de otra
                fallas = 0
            try:
                if row and fallas:  # un corte aislado se recupera solo: se anota desde el segundo
                    _anotar(db, row, f"{texto} Sigue el precio por minuto.")
            except Exception as otra:  # noqa: BLE001
                logger.warning("IOL en vivo: aviso sin registrar (%s)", type(otra).__name__)
        time.sleep(ESPERAS[min(fallas, len(ESPERAS) - 1)])
        fallas += 1


def _guardar_siempre(db, cola):
    """Hilo aparte: si la base está ocupada, la conexión con IOL no se entera."""
    filas = []
    while True:
        try:
            filas.append(cola.get(timeout=60))
        except queue.Empty:
            pass
        time.sleep(1)  # de a tandas: una escritura por segundo como mucho
        while not cola.empty():
            filas.append(cola.get())
        try:
            with db.begin() as c:
                guardar(c, filas)
            filas = []
        except Exception as exc:  # noqa: BLE001 - se reintenta con las mismas
            logger.error("IOL en vivo: operaciones sin guardar todavía (%s)", type(exc).__name__)


def mirar(db):
    cola = queue.Queue()
    for tarea, nombre in ((_conectar_siempre, "iol-vivo"), (_guardar_siempre, "iol-vivo-base")):
        threading.Thread(target=tarea, args=(db, cola), daemon=True, name=nombre).start()


def llegan(c, now):
    """Si en los últimos minutos llegó alguna operación en vivo."""
    t = market_trades.c
    ultima = c.scalar(sa.select(sa.func.max(t.second)).where(t.day == now.date().isoformat()))
    return ultima is not None and mercado.segundo(now) - ultima <= RECIENTE
