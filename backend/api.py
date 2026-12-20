"""API del panel. No contiene credenciales ni clientes para operar en IOL."""

import hashlib
import logging
import os
import re
import secrets
import time
from datetime import datetime
from pathlib import Path
from typing import Annotated
from urllib.parse import urlsplit

import sqlalchemy as sa
from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.staticfiles import StaticFiles
from google.auth.exceptions import GoogleAuthError
from google.auth.transport.requests import Request as GoogleRequest
from google.oauth2.id_token import verify_oauth2_token
from pydantic import BaseModel, Field, StrictBool
from requests.exceptions import RequestException

from .store import (
    accounts,
    audit,
    connect,
    events,
    exclusive,
    register_account,
    sessions,
    snapshots,
    state,
    transaction,
)
from .worker import ZONE, slot


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def verify(credential, client):
    return verify_oauth2_token(credential, GoogleRequest(), client)


class Login(BaseModel):
    credential: str = Field(min_length=1, max_length=8192)


logger = logging.getLogger(__name__)


def configured_client():
    client = os.getenv("BROKER_GOOGLE_CLIENT_ID", "").strip()
    return (
        client
        if re.fullmatch(r"[a-zA-Z0-9_-]+\.apps\.googleusercontent\.com", client)
        else ""
    )


class Control(BaseModel):
    paused: StrictBool
    revision: int = Field(ge=0)


def create_app(db=None, verifier=verify):
    db = db if db is not None else connect()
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
        if not configured_client():
            raise HTTPException(401)
        with db.connect() as c:
            account_id = c.scalar(
                sa.select(sessions.c.account_id)
                .join(accounts, accounts.c.id == sessions.c.account_id)
                .where(sessions.c.digest == key, sessions.c.expires > int(time.time()))
            )
        if not account_id:
            raise HTTPException(401)
        return account_id, key

    def scoped_user(
        request: Request, session: Annotated[tuple[str, str], Depends(user)]
    ):
        if request.headers.get("x-broker-account") != session[0]:
            raise HTTPException(409)
        return session

    @app.get("/api/auth/config")
    def config():
        return {"clientId": configured_client()}

    @app.post("/api/auth/google")
    def login(body: Login, request: Request, response: Response):
        client = configured_client()
        if not client:
            raise HTTPException(503)
        try:
            claims = verifier(body.credential, client)
        except (ValueError, GoogleAuthError, RequestException):
            logger.warning("Google: identidad inválida")
            raise HTTPException(401) from None
        subject, email = claims.get("sub"), claims.get("email")
        if (
            not isinstance(subject, str)
            or not subject
            or len(subject) > 255
            or not isinstance(email, str)
            or not email
            or len(email) > 254
            or claims.get("email_verified") is not True
        ):
            logger.warning("Google: identidad sin correo verificado")
            raise HTTPException(403)
        raw = secrets.token_urlsafe(32)
        now = int(time.time())
        with transaction(db) as c:
            if configured_client() != client:
                raise HTTPException(503)
            account_id = register_account(c, subject, email)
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
                    digest=digest(raw), account_id=account_id, expires=now + 3600
                )
            )
            audit(c, account_id, "Acceso", "Inicio de sesión")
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
    def logout(
        response: Response, session: Annotated[tuple[str, str], Depends(scoped_user)]
    ):
        account_id, key = session
        with db.begin() as c:
            c.execute(
                sessions.delete().where(
                    sessions.c.digest == key, sessions.c.account_id == account_id
                )
            )
            audit(c, account_id, "Acceso", "Cierre de sesión")
        response.delete_cookie(
            cookie, path="/", secure=secure, httponly=True, samesite="strict"
        )
        return {"ok": True}

    @app.get("/api/status")
    def status(session: Annotated[tuple[str, str], Depends(user)]):
        account_id, _ = session
        with db.connect() as c:
            current = dict(
                c.execute(state.select().where(state.c.account_id == account_id))
                .mappings()
                .one()
            )
            current.pop("account_id")
            email = c.scalar(
                sa.select(accounts.c.email).where(accounts.c.id == account_id)
            )
            stamps = c.scalars(
                sa.select(snapshots.c.stamp)
                .where(snapshots.c.account_id == account_id)
                .order_by(snapshots.c.stamp.desc())
            ).all()
            recent = (
                c.execute(
                    events.select()
                    .where(events.c.account_id == account_id)
                    .order_by(events.c.id.desc())
                    .limit(40)
                )
                .mappings()
                .all()
            )
        now = datetime.now(ZONE)
        return dict(
            **current,
            accountContext=account_id,
            email=email,
            stamps=stamps,
            events=[
                {k: v for k, v in row.items() if k != "account_id"} for row in recent
            ],
            inWindow=bool(slot(now)),
            online=bool(
                current["heartbeat"] and time.time() - current["heartbeat"] < 50
            ),
        )

    @app.get("/api/cut")
    def cut(stamp: str, session: Annotated[tuple[str, str], Depends(scoped_user)]):
        account_id, _ = session
        with db.connect() as c:
            data = c.scalar(
                sa.select(snapshots.c.data).where(
                    snapshots.c.account_id == account_id, snapshots.c.stamp == stamp
                )
            )
        if data is None:
            raise HTTPException(404)
        return data

    @app.post("/api/control")
    def control(
        body: Control, session: Annotated[tuple[str, str], Depends(scoped_user)]
    ):
        account_id, _ = session
        with exclusive(db, account_id) as (c, row):
            if row["revision"] != body.revision:
                raise HTTPException(409)
            if body.paused != row["paused"]:
                c.execute(
                    state.update()
                    .where(state.c.account_id == account_id)
                    .values(paused=body.paused, revision=row["revision"] + 1)
                )
                audit(
                    c,
                    account_id,
                    "Control",
                    "Pausa de la cuenta" if body.paused else "Reanudación de la cuenta",
                )
        return {"ok": True}

    path = Path(__file__).resolve().parents[1] / "frontend/dist"
    if path.is_dir():
        app.mount("/", StaticFiles(directory=path, html=True))
    return app
