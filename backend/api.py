"""API del panel. No contiene credenciales ni clientes para operar en IOL."""

import hashlib
import os
import secrets
import time
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit

import sqlalchemy as sa
from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.staticfiles import StaticFiles
from google.auth.exceptions import GoogleAuthError
from google.auth.transport.requests import Request as GoogleRequest
from google.oauth2.id_token import verify_oauth2_token
from pydantic import BaseModel, Field, StrictBool
from requests.exceptions import RequestException

from .store import audit, connect, events, exclusive, sessions, snapshots, state
from .worker import ZONE, slot


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def verify(credential, client):
    return verify_oauth2_token(credential, GoogleRequest(), client)


class Login(BaseModel):
    credential: str = Field(min_length=1, max_length=8192)


class Control(BaseModel):
    paused: StrictBool
    revision: int = Field(ge=0)


def create_app(db=None, verifier=verify):
    db = db if db is not None else connect()
    client = os.getenv("BROKER_GOOGLE_CLIENT_ID", "").strip()
    owner = os.getenv("BROKER_GOOGLE_SUB", "").strip()
    origin = os.getenv("BROKER_ORIGIN", "http://localhost:8000").rstrip("/")
    url = urlsplit(origin)
    secure = url.scheme == "https"
    if (
        not url.hostname
        or url.path
        or url.query
        or url.fragment
        or url.username
        or (
            not secure
            and not (
                url.scheme == "http" and url.hostname in ("localhost", "127.0.0.1")
            )
        )
    ):
        raise ValueError("Origen inválido. Usar HTTPS o localhost para desarrollo.")
    cookie = "__Host-broker" if secure else "broker_local"
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)

    @app.middleware("http")
    async def protect(request: Request, call_next):
        if request.method not in ("GET", "HEAD") and (
            request.headers.get("origin") != origin
            or request.headers.get("x-broker") != "panel"
        ):
            return Response(status_code=403)
        response = await call_next(request)
        response.headers.update(
            {
                "Cache-Control": "no-store",
                "X-Content-Type-Options": "nosniff",
                "X-Frame-Options": "DENY",
                "Referrer-Policy": "strict-origin-when-cross-origin",
                "Cross-Origin-Opener-Policy": "same-origin-allow-popups",
            }
        )
        return response

    def user(request: Request):
        key = digest(request.cookies.get(cookie, ""))
        with db.connect() as c:
            subject = c.scalar(
                sa.select(sessions.c.subject).where(
                    sessions.c.digest == key, sessions.c.expires > int(time.time())
                )
            )
        if not owner or not client or subject != owner:
            raise HTTPException(401)
        return key

    @app.get("/api/auth/config")
    def config():
        return {"clientId": client if owner else ""}

    @app.post("/api/auth/google")
    def login(body: Login, request: Request, response: Response):
        if not client or not owner:
            raise HTTPException(503)
        try:
            claims = verifier(body.credential, client)
        except (ValueError, GoogleAuthError, RequestException):
            with db.begin() as c:
                audit(c, "Acceso", "No se pudo validar la identidad")
            raise HTTPException(401) from None
        if not claims.get("sub") or claims["sub"] != owner:
            with db.begin() as c:
                audit(c, "Acceso", "Cuenta no habilitada")
            raise HTTPException(403)
        raw = secrets.token_urlsafe(32)
        now = int(time.time())
        with db.begin() as c:
            c.execute(
                sessions.delete().where(
                    sa.or_(
                        sessions.c.expires <= now,
                        sessions.c.digest == digest(request.cookies.get(cookie, "")),
                    )
                )
            )
            c.execute(
                sessions.insert().values(
                    digest=digest(raw), subject=owner, expires=now + 3600
                )
            )
            audit(c, "Acceso", "Inicio de sesión")
        response.set_cookie(
            cookie,
            raw,
            httponly=True,
            secure=secure,
            samesite="strict",
            max_age=3600,
            path="/",
        )
        return {"ok": True}

    @app.post("/api/logout")
    def logout(response: Response, key: str = Depends(user)):
        with db.begin() as c:
            c.execute(sessions.delete().where(sessions.c.digest == key))
            audit(c, "Acceso", "Cierre de sesión")
        response.delete_cookie(
            cookie, path="/", secure=secure, httponly=True, samesite="strict"
        )
        return {"ok": True}

    @app.get("/api/status")
    def status(key: str = Depends(user)):
        with db.connect() as c:
            current = dict(c.execute(state.select()).mappings().one())
            stamps = c.scalars(
                sa.select(snapshots.c.stamp).order_by(snapshots.c.stamp.desc())
            ).all()
            recent = (
                c.execute(events.select().order_by(events.c.id.desc()).limit(40))
                .mappings()
                .all()
            )
        now = datetime.now(ZONE)
        return dict(
            **current,
            stamps=stamps,
            events=recent,
            inWindow=bool(slot(now)),
            online=bool(
                current["heartbeat"] and time.time() - current["heartbeat"] < 50
            ),
        )

    @app.get("/api/cut")
    def cut(stamp: str, key: str = Depends(user)):
        with db.connect() as c:
            data = c.scalar(
                sa.select(snapshots.c.data).where(snapshots.c.stamp == stamp)
            )
        if data is None:
            raise HTTPException(404)
        return data

    @app.post("/api/control")
    def control(body: Control, key: str = Depends(user)):
        with exclusive(db) as (c, row):
            if row["revision"] != body.revision:
                raise HTTPException(409)
            if body.paused != row["paused"]:
                c.execute(
                    state.update()
                    .where(state.c.id == 1)
                    .values(paused=body.paused, revision=row["revision"] + 1)
                )
                audit(
                    c,
                    "Control",
                    "Pausa global" if body.paused else "Reanudación global",
                )
        return {"ok": True}

    path = Path(__file__).resolve().parents[1] / "frontend/dist"
    if path.is_dir():
        app.mount("/", StaticFiles(directory=path, html=True))
    return app
