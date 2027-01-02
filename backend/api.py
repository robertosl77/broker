"""API del panel. No contiene credenciales. Con IOL solo consulta (decisión 135): no existe ningún envío de órdenes."""

import hashlib
import logging
import os
import re
import secrets
import time
from datetime import date, datetime
from datetime import time as clock_time
from pathlib import Path
from typing import Annotated, Literal
from urllib.parse import urlsplit

import sqlalchemy as sa
from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from google.auth.exceptions import GoogleAuthError, TransportError
from google.auth.transport.requests import Request as GoogleRequest
from google.oauth2.id_token import verify_oauth2_token
from pydantic import BaseModel, Field, SecretStr, StrictBool
from requests.exceptions import RequestException

from . import (
    alertas_datos,
    company_graphs,
    company_source_keys,
    config_corte,
    dia_real,
    empresas_sim,
    expertos_sim,
    historial,
    huecos,
    login_priority,
    news,
    news_external,
    news_free,
    panel_simulado,
    periodos,
    rapido,
    reposo,
    ritmo,
    session_policy,
    settings,
    strategies,
    version,
)
from .config import ORIGEN
from .iol import comparadas, cuentas, empresas, jornada, mercado, porcion, repaso
from .iol.cliente import IolError
from .news_providers import list_models
from .simulation import (
    active_run,
    agenda,
    al_reanudar,
    cada,
    curva_nueva,
    dia_terminado,
    en_dias_reales,
    espera_de_ia,
    espera_de_noticias,
    espera_del_motor,
    fijar_reloj,
    hora_visible,
    in_window,
    precios_cada,
    primer_dia,
    seguir_al_azar,
    start,
)
from .store import (
    accounts,
    audit,
    connect,
    database_problem,
    events,
    exclusive,
    register_account,
    sessions,
    sim_cuts,
    snapshots,
    state,
    transaction,
)
from .worker import ZONE


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


# Decisión 213: diferencia de hora tolerada entre esta PC y Google.
MARGEN_RELOJ_S = 60


# Límites técnicos del ingreso interactivo; no modifican los tiempos del motor.
AUTH_DB_WAIT_MS = 5000
AUTH_GOOGLE_TIMEOUT = (4, 8)


def verify(credential, client):
    transport = GoogleRequest()

    def bounded_request(*args, **kwargs):
        kwargs["timeout"] = AUTH_GOOGLE_TIMEOUT
        return transport(*args, **kwargs)

    return verify_oauth2_token(
        credential, bounded_request, client, clock_skew_in_seconds=MARGEN_RELOJ_S
    )


def auth_database_error(error):
    problem = database_problem(error)
    logger.warning("Acceso: base de datos (%s)", problem)
    reason = (
        "La base de datos está ocupada. Esperá unos segundos y volvé a intentar."
        if problem in ("lock_timeout", "pool_timeout") else
        "Broker no pudo acceder a la base de datos. Volvé a intentar; si persiste, revisá el servidor."
    )
    return HTTPException(503, reason)


def rechazo_google(error):
    """Decisión 213: (código, motivo para el usuario) de un ingreso rechazado.
    Nunca incluye la credencial ni el texto original del error."""
    if isinstance(error, (TransportError, RequestException)):
        return 503, (
            "Broker no pudo conectarse con Google para comprobar tu cuenta. "
            "Revisá internet, el antivirus o el proxy de esta PC."
        )
    reloj_pc = re.match(r"Token (used too early|expired), (\d+) < (\d+)", str(error))
    if reloj_pc:
        sentido = "atrasada" if reloj_pc[1] == "used too early" else "adelantada"
        return 401, (
            f"La hora de esta PC parece {sentido} y Google rechaza el ingreso. "
            "En Windows: Configuración, Hora e idioma, Fecha y hora, «Sincronizar ahora»."
        )
    if "wrong audience" in str(error):
        return 401, (
            "El permiso de Google es de otra aplicación. Recargá la página y revisá "
            "BROKER_GOOGLE_CLIENT_ID en .env."
        )
    return 401, "Google no validó el ingreso. Recargá la página y probá de nuevo."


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


class StartupDecision(BaseModel):
    decision: str = Field(pattern="^(continue|stop)$")
    missing: list[dict]


class ModeChange(BaseModel):
    mode: str = Field(pattern="^(simulation|real)$")


class Control(BaseModel):
    paused: StrictBool
    revision: int = Field(ge=0)
    random: StrictBool = False  # decisión 209: si ya no quedan días reales, seguir con precios al azar


def valid_provider_key(key):
    # Las claves son opacas; no asumir un formato fijo de un proveedor.
    # Excluir espacios internos, caracteres de control y saltos de línea en cabeceras.
    return 15 <= len(key) <= 4096 and all("!" <= char <= "~" for char in key)


class NewsConnection(BaseModel):
    id: str | None = Field(default=None, pattern=r"^[a-f0-9]{32}$")
    revision: int = Field(default=0, ge=0)
    provider: str = Field(pattern=r"^(GEMINI|OPENAI|ANTHROPIC)$")
    model: str = Field(pattern=r"^[A-Za-z0-9_.-]{1,100}$")
    key: SecretStr | None = None
    name: str | None = Field(default=None, max_length=60)  # sin enviar: se conserva el que tenía


class FreeNewsKey(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    key: SecretStr | None = None  # sin enviar: se conserva la guardada


class CompanySourceKey(FreeNewsKey):
    provider: str = Field(min_length=1, max_length=32)


class CompanySourceRemove(BaseModel):
    provider: str = Field(min_length=1, max_length=32)


class NewsSettings(BaseModel):
    incrementalMinutes: int = Field(ge=5, le=1440)


class SettingChange(BaseModel):
    key: str = Field(min_length=1, max_length=80)
    value: int | float | bool | str | list[int] | list[str] | None = None


class StrategyChoice(BaseModel):
    id: str = Field(min_length=1, max_length=64)
    horizon: str = Field(default="INTRADIA", max_length=16)


class NewsModels(BaseModel):
    provider: str = Field(pattern=r"^(GEMINI|OPENAI|ANTHROPIC)$")
    key: SecretStr | None = None
    id: str | None = Field(default=None, pattern=r"^[a-f0-9]{32}$")


class ExternalNews(BaseModel):
    text: str = Field(min_length=1, max_length=news_external.MAX_TEXTO * 2)
    save: StrictBool = False


class NewsDelete(BaseModel):
    id: str = Field(pattern=r"^[a-f0-9]{32}$")
    revision: int = Field(ge=0)


class IolAccess(BaseModel):
    user: SecretStr = Field(min_length=1, max_length=200)
    password: SecretStr = Field(min_length=1, max_length=200)


class IolPause(BaseModel):
    paused: StrictBool


class Favorites(BaseModel):
    active: StrictBool


class Company(BaseModel):
    symbol: str = Field(min_length=1, max_length=12)


class SimulationStart(BaseModel):
    clock: str = Field(pattern=r"^([01][0-9]|2[0-3]):[0-5][0-9]$")
    revision: int = Field(ge=0)
    speed: Literal[1, 60, 300, 600, 900] = 1  # decisiones 122 y 157
    repeatCurve: bool = False  # decisión 126: volver a usar la curva de la rueda actual
    oneDay: bool = False  # decisión 157: detenerse al terminar el día
    thenRandom: bool = False  # decisión 210: después del último día real, seguir al azar sin preguntar
    day: str = Field(default="", max_length=10)  # decisión 173: un día real grabado, en lugar de una curva al azar


class RecordedDay(BaseModel):
    """Lo que se usa del archivo de «Descargar jornada» para simular ese día en otra PC (decisión 173)."""
    formato: str = Field(default="", max_length=40)
    fuente: str = Field(default="", max_length=40)
    dia: str = Field(default="", max_length=10)
    precios: list[dict] = Field(default_factory=list, max_length=100)


# de cada decisión, lo que se ve recién al abrir su corte, que se pide aparte
SOLO_DEL_CORTE = {"recorrido", "rango_informativo", "calculos", "alcance", "incertidumbre", "fundamentos", "noticias", "tendencia", "propuesta"}


def create_app(db=None, verifier=verify):
    db = db if db is not None else connect()
    origin = os.getenv("BROKER_ORIGIN", ORIGEN).rstrip("/")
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
    local_session_config = not secure and url.hostname in ("localhost", "127.0.0.1")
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
        raw = request.cookies.get(cookie)
        if not raw or not configured_client():
            raise HTTPException(401)
        key = digest(raw)
        try:
            with db.connect() as c:
                account_id = c.scalar(
                    sa.select(sessions.c.account_id)
                    .join(accounts, accounts.c.id == sessions.c.account_id)
                    .where(sessions.c.digest == key, sessions.c.expires > int(time.time()))
                )
        except (sa.exc.OperationalError, sa.exc.TimeoutError) as error:
            raise auth_database_error(error) from None
        if not account_id:
            raise HTTPException(401)
        return account_id, key

    def scoped_user(
        request: Request, session: Annotated[tuple[str, str], Depends(user)]
    ):
        if request.headers.get("x-broker-account") != session[0]:
            raise HTTPException(409)
        return session

    def set_session_cookie(response, raw, seconds):
        response.set_cookie(
            cookie, raw, httponly=True, secure=secure, samesite="strict",
            max_age=seconds, path="/",
        )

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
        except (ValueError, GoogleAuthError, RequestException) as error:
            codigo, motivo = rechazo_google(error)
            logger.warning("Google: ingreso rechazado (%s). %s", type(error).__name__, motivo)
            raise HTTPException(codigo, motivo) from None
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
        try:
            with login_priority.request(db), transaction(db, lock_timeout_ms=AUTH_DB_WAIT_MS) as c:
                now = int(time.time())
                if configured_client() != client:
                    raise HTTPException(503)
                account_id = register_account(c, subject, email)
                seconds = session_policy.hours(c, account_id, local_session_config) * 3600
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
                        digest=digest(raw), account_id=account_id, expires=now + seconds
                    )
                )
                audit(c, account_id, "Acceso", "Inicio de sesión")
        except (sa.exc.OperationalError, sa.exc.TimeoutError) as error:
            raise auth_database_error(error) from None
        set_session_cookie(response, raw, seconds)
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
            now = datetime.now(ZONE)
            run = active_run(c, account_id)
            simulated = hora_visible(c, run, now) if run else None
            limite = min(filter(None, (espera_de_noticias(c, run, now), espera_de_ia(c, run), espera_del_motor(c, run))), default=None) if run else None
            day_done = bool(run) and dia_terminado(c, run)
            sin_mas_dias = day_done and al_reanudar(c, run, now) is None  # decisión 173: no quedan días reales grabados
            schedule = agenda(c, run, simulated)
            schedule[-1] = expertos_sim.paso(c, run, schedule[-1])
            mode = news.selected_mode(c, account_id)
            news_state = news_free.public_state(c, account_id, now)
            sim = (run, simulated)
            schedule[:1] = news_free.linea(c, now, news.news_step(c, account_id, now, view=news_state), sim)  # decisión 260: el mismo grafo
            real_schedule = jornada.agenda(c, account_id, now, news.news_step(c, account_id, now, view=news_state))
            real_schedule[:1] = news_free.linea(c, now, real_schedule[0])  # decisiones 255 y 256: las tres búsquedas y, después, el grafo
            # I-095: verificación informativa inmediatamente después del grafo de noticias, no es una condición de apertura.
            for timeline, mode_graph, clock in ((real_schedule, "real", now), (schedule, "simulation", simulated)):
                idx = next((i for i, step in enumerate(timeline) if step["key"] == "open"), len(timeline))
                timeline.insert(idx, company_graphs.paso(c, account_id, mode_graph, now, clock))
            simulada = strategies.label(strategies.active(c, account_id))[0]  # decisión 285: puede no ser la de Real
            real = jornada.estado(c, account_id, now) | {"open": reposo.real(c, now)}
            avisos = alertas_datos.vigentes(c, account_id, mode, real, news_state) + news_free.alertas(c, now, None if mode == "real" else sim)
            news_state["graph"] = news_free.en_el_grafo(c, account_id, news_state["graph"], now)
            news_state["quality"] = news.graph_quality(news_state["graph"]) if news_state["graph"] else None
            news_state["otherDay"] = news_free.aclaracion(sim, now) if mode == "simulation" else ""
            ma_periods = settings.get(c, "tecnica.medias_moviles.periodos")
            trend = {k: settings.get(c, f"tecnica.tendencia.{k}") for k in ("ventana", "cantidad")}
            levels = {k: settings.get(c, f"tecnica.soporte_resistencia.{k}") for k in ("tolerancia_pct", "toques")}
            patterns = {k: settings.get(c, f"tecnica.{de}.{k}") for de, k in (
                ("patrones_precio", "ruptura_pct"), ("patrones_precio", "cierres"), ("confirmacion_volumen", "dias"), ("confirmacion_volumen", "barras"))}
            cut_minutes = cada(c, run, simulated.date().isoformat()) if run else ritmo.cada_simulada(c, account_id)
            visual_cut_minutes = settings.get(c, "nivel4.frecuencia_visual_cortes_min")
            chart_hidden = settings.get(c, "grafico.ocultos", account_id)
            trabajando = (reposo.trabajando(c, now, account_id, mode, run["id"] if run else None)
                          or "running" in (news_state["status"], news_state["activity"]["status"]))
            if run:
                stamps = c.scalars(
                    sa.select(sim_cuts.c.stamp)
                    # solo el último día: la simulación sigue día tras día (decisión 131)
                    .where(sim_cuts.c.run_id == run["id"], sim_cuts.c.stamp >= sa.select(
                        sa.func.substr(sa.func.max(sim_cuts.c.stamp), 1, 10)).where(sim_cuts.c.run_id == run["id"]).scalar_subquery())
                    .order_by(sim_cuts.c.stamp.desc())
                ).all()
            else:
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
        return dict(
            **current,
            working=trabajando,
            accountContext=account_id,
            email=email,
            stamps=stamps,
            events=[
                {k: v for k, v in row.items() if k != "account_id"} for row in recent
            ],
            inWindow=in_window(simulated) if simulated else False,
            simulation={"runId": run["id"], "virtualEpoch": simulated.timestamp(), "speed": run.get("speed") or 1,
                        "curve": run.get("curve") or 0, "stopped": bool(run.get("paused_at")),
                        "oneDay": bool(run.get("one_day")), "thenRandom": bool(run.get("then_random")), "dayDone": day_done,
                        "replay": primer_dia(run) if run.get("replay") else None, "noMoreDays": day_done and sin_mas_dias,
                        "randomFrom": run.get("random_from"), "realResult": run.get("real_result"),
                        "waitAt": limite.timestamp() if limite else None}
            if run
            else None,
            agenda=schedule,
            realAgenda=real_schedule,
            realEpoch=now.timestamp(),
            real=real,
            simStrategy=simulada,
            dataAlerts=avisos,
            mode=mode,
            news=news_state,
            maPeriods=ma_periods,
            trend=trend,
            levels=levels,
            patterns=patterns,
            chartHidden=chart_hidden,
            cutMinutes=cut_minutes,
            visualCutMinutes=visual_cut_minutes,
            online=bool(
                current["heartbeat"] and time.time() - current["heartbeat"] < 50
            ),
        )

    @app.get("/api/news/connections")
    def news_connections_list(
        session: Annotated[tuple[str, str], Depends(scoped_user)],
    ):
        with db.connect() as c:
            if not news.is_admin(c, session[0]):
                raise HTTPException(403)
            return {
                "connections": news.list_connections(c),
                "providers": {
                    key: {"label": item["label"]}
                    for key, item in news.PROVIDERS.items()
                },
            }

    @app.post("/api/news/connections")
    def configure_news(
        body: NewsConnection, session: Annotated[tuple[str, str], Depends(scoped_user)]
    ):
        key = body.key.get_secret_value().strip() if body.key else ""
        if key and not valid_provider_key(key):
            raise HTTPException(400, "Formato de clave inválido")
        try:
            news.save_connection(db, session[0], body.model_dump(exclude={"key"}), key)
        except PermissionError:
            raise HTTPException(403) from None
        except news.NewsBusy:
            raise HTTPException(
                409, "Broker está buscando noticias en este momento. Probá de nuevo en un minuto."
            ) from None
        except LookupError:
            raise HTTPException(409, "La conexión cambió") from None
        except (OSError, ValueError):
            raise HTTPException(
                400, "Configuración inválida o cifrado no disponible"
            ) from None
        return {"ok": True}

    @app.get("/api/news/free-key")
    def free_news_key(session: Annotated[tuple[str, str], Depends(scoped_user)]):
        with db.connect() as c:
            if not news.is_admin(c, session[0]):
                raise HTTPException(403)
            return {"key": news_free.publica(c)}

    @app.post("/api/news/free-key")
    def save_free_news_key(body: FreeNewsKey, session: Annotated[tuple[str, str], Depends(scoped_user)]):
        key = body.key.get_secret_value().strip() if body.key else ""
        if not body.name.strip():
            raise HTTPException(400, "Ponele un nombre a la clave.")
        if key and not valid_provider_key(key):
            raise HTTPException(400, "La clave está incompleta o tiene espacios. Copiala de nuevo.")
        try:
            return {"notice": news_free.guardar_clave(db, session[0], body.name, key)}
        except PermissionError:
            raise HTTPException(403) from None
        except ValueError as e:
            raise HTTPException(400, str(e)) from None
        except OSError:
            raise HTTPException(400, "No se pudo cifrar la clave en esta PC.") from None

    @app.post("/api/news/free-key/delete")
    def remove_free_news_key(session: Annotated[tuple[str, str], Depends(scoped_user)]):
        try:
            news_free.borrar_clave(db, session[0])
        except PermissionError:
            raise HTTPException(403) from None
        return {"ok": True}

    @app.get("/api/news/export")
    def news_export(session: Annotated[tuple[str, str], Depends(scoped_user)], full: bool = False):
        with db.connect() as c:
            view = news_free.public_state(c, session[0])
            data = {"exportedAt": datetime.now(ZONE).isoformat(timespec="seconds"),
                    "note": "Fuentes gratuitas y evidencia previa; no certifica cobertura histórica.",
                    "acquisition": view["acquisition"], "graph": news_free.en_el_grafo(c, session[0], view["graph"], full=full)}
            data["quality"] = news.graph_quality(data["graph"]) if data["graph"] else None
        return JSONResponse(
            data,
            headers={"Content-Disposition": 'attachment; filename="grafo-noticias.json"',
                     "Cache-Control": "no-store"},
        )

    @app.post("/api/news/settings")
    def news_settings_save(
        body: NewsSettings, session: Annotated[tuple[str, str], Depends(scoped_user)]
    ):
        try:
            minutes = news.set_incremental_minutes(db, session[0], body.incrementalMinutes)
        except PermissionError:
            raise HTTPException(403) from None
        except ValueError:
            raise HTTPException(400, "Frecuencia fuera de rango") from None
        return {"incrementalMinutes": minutes}

    def settings_view(c, account_id):
        admin = news.is_admin(c, account_id)
        items = settings.state(c, account_id, admin)
        if local_session_config:
            items.append(session_policy.item(c, account_id))
        return {"items": items, "admin": admin}

    @app.get("/api/settings")
    def settings_state(session: Annotated[tuple[str, str], Depends(scoped_user)]):
        with db.connect() as c:
            return settings_view(c, session[0])

    @app.post("/api/settings")
    def settings_save(
        body: SettingChange, request: Request, response: Response,
        session: Annotated[tuple[str, str], Depends(scoped_user)]
    ):
        if body.key == session_policy.KEY:
            if not local_session_config:
                raise HTTPException(403, "Disponible solo en desarrollo local.")
            # No renovar por consultas de fondo; solamente por un guardado explícito.
            try:
                with login_priority.request(db), transaction(db, lock_timeout_ms=AUTH_DB_WAIT_MS) as c:
                    seconds = session_policy.change(c, *session, body.value, int(time.time()))
            except ValueError as error:
                raise HTTPException(400, str(error)) from None
            except PermissionError:
                raise HTTPException(401) from None
            except (sa.exc.OperationalError, sa.exc.TimeoutError) as error:
                raise auth_database_error(error) from None
            set_session_cookie(response, request.cookies[cookie], seconds)
            with db.connect() as c:
                return settings_view(c, session[0])
        try:
            with login_priority.request(db):
                settings.save(db, session[0], body.key, body.value, news.is_admin)
        except PermissionError:
            raise HTTPException(403) from None
        except KeyError:
            raise HTTPException(404, "Parámetro inexistente") from None
        except ValueError as e:
            raise HTTPException(400, str(e)) from None
        if body.key == empresas.MAXIMO:
            empresas.cambio_el_maximo(db)
        with db.connect() as c:
            return settings_view(c, session[0])

    @app.get("/api/strategies")
    def strategies_state(session: Annotated[tuple[str, str], Depends(scoped_user)]):
        with db.connect() as c:
            return strategies.state(c, session[0])

    @app.post("/api/strategies/activate")
    def strategies_activate(
        body: StrategyChoice, session: Annotated[tuple[str, str], Depends(scoped_user)]
    ):
        try:
            with login_priority.request(db):
                strategies.activate(db, session[0], body.id, body.horizon)
        except ValueError:
            raise HTTPException(400, "Estrategia o plazo no disponible") from None
        except FileExistsError:
            raise HTTPException(409, "Esa estrategia ya está vigente") from None
        except sa.exc.OperationalError:
            raise HTTPException(503, "Broker está ocupado: la estrategia no se cambió") from None
        with db.connect() as c:
            return strategies.state(c, session[0])

    @app.post("/api/news/models")
    def news_models(
        body: NewsModels, session: Annotated[tuple[str, str], Depends(scoped_user)]
    ):
        key = body.key.get_secret_value().strip() if body.key else ""
        with db.connect() as c:
            if not news.is_admin(c, session[0]):
                raise HTTPException(403)
            if not key and body.id:
                try:
                    key = news.saved_key(c, body.id, body.provider)
                except (ValueError, OSError):
                    raise HTTPException(
                        400, "Ingresá la clave del proveedor."
                    ) from None
        if not valid_provider_key(key):
            raise HTTPException(
                400,
                "La clave está vacía, incompleta o contiene espacios internos o caracteres de control.",
            )
        try:
            return {"models": list_models(body.provider, key)}
        except news.NewsError as exc:
            raise HTTPException(
                {"credentials": 400, "quota": 429}.get(exc.code, 502), str(exc)
            ) from None

    @app.post("/api/news/connections/delete")
    def remove_news_connection(
        body: NewsDelete, session: Annotated[tuple[str, str], Depends(scoped_user)]
    ):
        try:
            news.delete_connection(db, session[0], body.id, body.revision)
        except PermissionError:
            raise HTTPException(403) from None
        except LookupError:
            raise HTTPException(409) from None
        return {"ok": True}

    @app.post("/api/news/refresh")
    def refresh_news(session: Annotated[tuple[str, str], Depends(scoped_user)]):
        try:
            news_free.request_update(db, session[0], datetime.now(ZONE))
        except PermissionError:
            raise HTTPException(403) from None
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from None
        with db.connect() as c:
            view = news_free.public_state(c, session[0])
            return {**view, "graph": news_free.en_el_grafo(c, session[0], view["graph"])}

    @app.get("/api/news/external")
    def external_news_request(
        session: Annotated[tuple[str, str], Depends(scoped_user)], days: int = 7, symbols: str = ""
    ):
        # Evidencia manual complementaria, sin reactivar la cola legada de IA.
        if days == news_external.PENDIENTE:
            raise HTTPException(400, "Elegí un período explícito; la cola anterior de IA ya no se ejecuta.")
        elegidas = {s for s in symbols.split(",") if s}
        with db.connect() as c:
            try:
                text = news_external.pedido(c, session[0], datetime.now(ZONE), days, elegidas)
            except ValueError as e:
                raise HTTPException(400, str(e)) from None
            return {"text": text, "companies": list(news_external.buscables(c, session[0])), "days": news_external.DIAS,
                    "pendingSince": None}

    @app.post("/api/news/external")
    def external_news_receive(
        body: ExternalNews, session: Annotated[tuple[str, str], Depends(scoped_user)]
    ):
        result = news_external.recibir(db, session[0], datetime.now(ZONE), body.text, body.save)
        if result.get("summary"):
            result["summary"].pop("incremental", None)  # no acredita la adquisición gratuita
        return result

    @app.get("/api/version")
    def code_version(session: Annotated[tuple[str, str], Depends(user)]):
        return version.info()

    @app.get("/api/news/startup")
    def news_startup(session: Annotated[tuple[str, str], Depends(scoped_user)]):
        with db.connect() as c:
            return news.startup_state(c, session[0], datetime.now(ZONE))

    @app.post("/api/news/startup")
    def news_startup_decision(
        body: StartupDecision,
        session: Annotated[tuple[str, str], Depends(scoped_user)],
    ):
        # La respuesta vale solo para esta jornada y la brecha que se mostró.
        try:
            return news.startup_decision(
                db, session[0], datetime.now(ZONE), body.decision, body.missing
            )
        except ValueError:
            raise HTTPException(409) from None

    @app.get("/api/cut")
    def cut(
        stamp: str,
        session: Annotated[tuple[str, str], Depends(scoped_user)],
        runId: str | None = None,
    ):
        account_id, _ = session
        with db.connect() as c:
            run = active_run(c, account_id)
            real = jornada.rueda(c, account_id)
            if real and runId == real["id"]:  # decisión 135: el corte de la jornada con precios de IOL
                run = real
            if runId is not None and runId != (run["id"] if run else ""):
                raise HTTPException(409)
            if run:
                data = c.scalar(
                    sa.select(sim_cuts.c.data).where(
                        sim_cuts.c.run_id == run["id"], sim_cuts.c.stamp == stamp
                    )
                )
                if data is None and run["source"] == "iol" and stamp == f"{datetime.now(ZONE).date()} 00:00":
                    data = jornada.vista_preparada(c, run, stamp[:10])  # decisión 241: hoy, antes de su primer corte
            else:
                data = c.scalar(
                    sa.select(snapshots.c.data).where(
                        snapshots.c.account_id == account_id, snapshots.c.stamp == stamp
                    )
                )
            if data is not None:
                data = panel_simulado.completar_estimados(c, account_id, stamp, data)
                if run:
                    data = panel_simulado.completar_ejecuciones(c, run["id"], stamp, data)
                data = periodos.agregar(data, stamp, settings.values(c, account_id))
                if run and run["source"] == "iol":
                    data = huecos.para_el_dibujo(c, data, stamp)
        if data is None:
            raise HTTPException(404)
        # la pantalla no usa `dayConfig` y tiene datos del dueño (decisión 78); de los cortes anteriores, solo lo que dibuja: con un análisis
        # por minuto el resto serían megas en cada consulta (decisión 261)
        liviano = {campo: [{k: v for k, v in x.items() if k not in SOLO_DEL_CORTE} for x in data[campo]] for campo in ("dayDecisions", "dayProjections") if data.get(campo)}
        # decisión 310: son varios megas por segundo con la simulación acelerada; convertirlos campo por campo trababa toda la pantalla
        return Response(rapido.guardar({k: v for k, v in (data | liviano).items() if k != "dayConfig"}), media_type="application/json")

    @app.post("/api/mode")
    def change_mode(
        body: ModeChange, session: Annotated[tuple[str, str], Depends(scoped_user)]
    ):
        with login_priority.request(db), exclusive(db, session[0]) as (c, _):
            news.select_mode(c, session[0], body.mode)
        return {"mode": body.mode}

    # --- IOL (decisión 135): cada cuenta conecta la suya, solo lectura ---
    def iol_publico(account_id):
        with db.connect() as c:
            return cuentas.publico(c, account_id)

    @app.get("/api/iol")
    def iol_state(session: Annotated[tuple[str, str], Depends(scoped_user)]):
        return iol_publico(session[0])

    @app.post("/api/iol/connect")
    def iol_connect(body: IolAccess, session: Annotated[tuple[str, str], Depends(scoped_user)]):
        try:
            cuentas.conectar(db, session[0], body.user.get_secret_value().strip(), body.password.get_secret_value(), datetime.now(ZONE))
        except IolError as e:
            raise HTTPException(400 if e.codigo == "CREDENCIALES" else 502, str(e)) from None
        except (OSError, ValueError):
            raise HTTPException(500, "No se pudo guardar la clave cifrada en esta PC.") from None
        return iol_publico(session[0])

    @app.post("/api/iol/disconnect")
    def iol_disconnect(session: Annotated[tuple[str, str], Depends(scoped_user)]):
        cuentas.desconectar(db, session[0])
        return iol_publico(session[0])

    @app.post("/api/iol/sync")
    def iol_sync(session: Annotated[tuple[str, str], Depends(scoped_user)]):
        """Vuelve a leer saldo, tenencias y operaciones. Si IOL falla, el motivo va en `detail` y se ve lo último conocido."""
        cuentas.sincronizar(db, session[0], datetime.now(ZONE))
        return iol_publico(session[0])

    @app.post("/api/iol/pause")
    def iol_pause(body: IolPause, session: Annotated[tuple[str, str], Depends(scoped_user)]):
        try:
            cuentas.pausar(db, session[0], body.paused)
        except LookupError:
            raise HTTPException(409, "Conectá primero tu cuenta de IOL.") from None
        return iol_publico(session[0])

    # empresas en seguimiento (decisión 142): cada cuenta tiene la suya y la cambia (decisión 168)
    # la simulación tiene otra, separada (decisión 156)
    def empresas_publico(account_id, mode="real"):
        with db.connect() as c:
            lista = (empresas_sim if mode == "simulation" else empresas).publico(c, account_id, settings.values(c, account_id))
            return lista | {"history": historial.resumen(c, [x["symbol"] for x in lista["items"]], datetime.now(ZONE))}

    def conexion(account_id, falta):
        """Su conexión con IOL, o un aviso si no la tiene."""
        with db.connect() as c:
            row = cuentas.fila(c, account_id)
        if not row or not row["secret"]:
            raise HTTPException(409, falta)
        return row

    @app.get("/api/companies")
    def companies(session: Annotated[tuple[str, str], Depends(scoped_user)], mode: Literal["real", "simulation"] = "real"):
        return empresas_publico(session[0], mode)

    @app.post("/api/companies/add")
    def add_company(body: Company, session: Annotated[tuple[str, str], Depends(scoped_user)], mode: Literal["real", "simulation"] = "real"):
        if mode == "simulation":
            try:
                empresas_sim.agregar(db, session[0], body.symbol)
            except ValueError as e:
                raise HTTPException(400, str(e)) from None
            return empresas_publico(session[0], mode)
        row = conexion(session[0], "Conectá primero tu cuenta de IOL: Broker comprueba ahí el símbolo.")
        try:
            empresas.agregar(db, session[0], body.symbol, cuentas.cliente(row), datetime.now(ZONE))
        except ValueError as e:
            raise HTTPException(400, str(e)) from None
        except IolError as e:
            raise HTTPException(502, str(e)) from None
        return empresas_publico(session[0])

    @app.get("/api/companies/graph")
    def get_company_graph(symbol: str, session: Annotated[tuple[str, str], Depends(scoped_user)], mode: Literal["real", "simulation"] = "real"):
        with db.connect() as c:
            if symbol not in company_graphs.catalog(c, session[0], mode):
                raise HTTPException(404, "La empresa no pertenece a tu seguimiento ni archivo.")
            return company_graphs.publico(c, symbol)

    @app.get("/api/companies/graph/neighbors")
    def company_graph_neighbors(symbol: str, node: str, session: Annotated[tuple[str, str], Depends(scoped_user)],
                                mode: Literal["real", "simulation"] = "real"):
        with db.connect() as c:
            catalog = company_graphs.known_catalog(c, session[0], mode)
            allowed = set(catalog)
            archived = {s for s,row in catalog.items() if row["archived"]}
            result = company_graphs.neighborhood(c, symbol, node, allowed, archived=archived, catalogo=catalog)
            if result is None:
                raise HTTPException(404, "No hay un nodo registrado en los perfiles de tu seguimiento o archivo.")
            return result

    @app.post("/api/companies/graph/batch")
    def request_company_graph_batch(session: Annotated[tuple[str, str], Depends(scoped_user)],
                                    mode: Literal["real", "simulation"] = "real"):
        with transaction(db) as c:
            catalog = company_graphs.known_catalog(c, session[0], mode)
            return {"queued": company_graphs.pedir_lista(c, catalogo=catalog), "scope": len(catalog)}

    @app.post("/api/companies/graph")
    def request_company_graph(body: Company, session: Annotated[tuple[str, str], Depends(scoped_user)], mode: Literal["real", "simulation"] = "real"):
        with transaction(db) as c:
            row = company_graphs.catalog(c, session[0], mode).get(body.symbol)
            if not row:
                raise HTTPException(404, "La empresa no pertenece a tu seguimiento ni archivo.")
            if mode == "simulation" and row["name"] == row["symbol"]:
                raise HTTPException(400, "El símbolo simulado no tiene una identidad empresarial conocida.")
            company_graphs.pedir(c, row["symbol"], row["name"], row["kind"], force=True)
            return company_graphs.publico(c, body.symbol)

    @app.get("/api/companies/graph/sources")
    def company_graph_sources(session: Annotated[tuple[str, str], Depends(scoped_user)]):
        with db.connect() as c:
            if not news.is_admin(c, session[0]):
                raise HTTPException(403)
            return {"sources": company_source_keys.public(c)}

    @app.post("/api/companies/graph/sources/key")
    def save_company_graph_key(body: CompanySourceKey, session: Annotated[tuple[str, str], Depends(scoped_user)]):
        key = body.key.get_secret_value().strip() if body.key else ""
        with transaction(db) as c:
            if not news.is_admin(c, session[0]):
                raise HTTPException(403)
            if key and not valid_provider_key(key):
                raise HTTPException(400, "La clave está incompleta o tiene espacios.")
            try:
                company_source_keys.save(c, body.provider, body.name, key)
            except ValueError as e:
                raise HTTPException(400, str(e)) from None
            except OSError:
                raise HTTPException(400, "No se pudo cifrar la clave en esta PC.") from None
            audit(c, session[0], "Empresas", "Configuración de clave empresarial actualizada")
        return {"ok": True}

    @app.post("/api/companies/graph/sources/key/delete")
    def delete_company_graph_key(body: CompanySourceRemove, session: Annotated[tuple[str, str], Depends(scoped_user)]):
        with transaction(db) as c:
            if not news.is_admin(c, session[0]):
                raise HTTPException(403)
            try:
                company_source_keys.remove(c, body.provider)
            except ValueError as e:
                raise HTTPException(400, str(e)) from None
            audit(c, session[0], "Empresas", "Clave empresarial eliminada")
        return {"ok": True}

    @app.post("/api/companies/archive")
    def archive_company(body: Company, session: Annotated[tuple[str, str], Depends(scoped_user)], mode: Literal["real", "simulation"] = "real"):
        try:
            (empresas_sim if mode == "simulation" else empresas).archivar(db, session[0], body.symbol)
        except ValueError as e:
            raise HTTPException(400, str(e)) from None
        return empresas_publico(session[0], mode)

    # el último mes real de cada empresa (decisión 195)
    def historial_publico(c, account, simbolo):
        now, iol = datetime.now(ZONE), cuentas.fila(c, account)
        # decisión 209: lo que esa cuenta compró y vendió en IOL cada día. Se muestra solo en Real
        hechas = [{k: o[k] for k in ("id", "stamp", "side", "qty", "price")} for o in ((iol or {}).get("portfolio") or {}).get("operations") or ()
                  if o["symbol"] == simbolo and o["done"] and o["currency"] == "ARS" and o["price"]]
        return historial.resumen(c, [simbolo], now)[simbolo] | {"symbol": simbolo, "items": historial.dias(c, simbolo, now), "operations": hechas}

    @app.get("/api/companies/history")
    def company_history(symbol: str, session: Annotated[tuple[str, str], Depends(scoped_user)]):
        if not historial.valido(symbol):
            raise HTTPException(400, "Ese símbolo no es válido.")
        with db.connect() as c:
            return historial_publico(c, session[0], symbol)

    @app.post("/api/companies/history")
    def bring_history(body: Company, session: Annotated[tuple[str, str], Depends(scoped_user)]):
        """Pide de nuevo el mes de una empresa que esa cuenta sigue. Lo descarga el motor."""
        with transaction(db) as c:
            if body.symbol not in {s for s, *_ in [*empresas.seguidas(c, session[0]), *empresas_sim.seguidas(c, session[0])]}:
                raise HTTPException(400, "Broker no sigue esa empresa.")
            historial.pedir(c, body.symbol, siempre=True)
            return historial_publico(c, session[0], body.symbol)

    @app.post("/api/companies/favorites")
    def follow_favorites(body: Favorites, session: Annotated[tuple[str, str], Depends(scoped_user)]):
        """Opción de seguir los favoritos de IOL de la cuenta (decisión 146)."""
        row = conexion(session[0], "Conectá primero tu cuenta de IOL.")
        empresas.usar_favoritos(db, session[0], body.active)
        if body.active:
            try:
                empresas.traer_favoritos(db, session[0], cuentas.cliente(row), datetime.now(ZONE))
            except IolError as e:
                raise HTTPException(502, str(e)) from None
        return empresas_publico(session[0])

    # la jornada según cada estrategia (decisión 144). Con `runId`, la de la simulación en curso (decisión 156)
    def jornada_vista(c, account_id, run_id, day=""):
        """(rueda, su último día, id de la simulación o None si es la real)."""
        from . import jornadas_vista
        run = active_run(c, account_id) if run_id else jornada.rueda(c, account_id)
        if run_id and (not run or run["id"] != run_id):
            raise HTTPException(404, "Esa simulación ya no está disponible.")
        if day:
            try:
                existe = c.scalar(sa.select(sim_cuts.c.stamp).where(jornadas_vista.filtro(run["id"], day)).limit(1)) if run else None
            except ValueError:
                raise HTTPException(400, "Fecha inválida.") from None
            if not existe:
                raise HTTPException(404, "No hay datos guardados para esa jornada.")
        return run, day or jornada.ultimo_dia(c, run), run_id or None

    @app.get("/api/iol/journeys")
    def iol_journeys(session: Annotated[tuple[str, str], Depends(scoped_user)], runId: str = ""):
        from . import jornadas_vista
        with db.connect() as c:
            run, _, _ = jornada_vista(c, session[0], runId)
            return jornadas_vista.dias(c, run["id"]) if run else []

    @app.get("/api/iol/journey")
    def iol_journey(day: str, session: Annotated[tuple[str, str], Depends(scoped_user)], runId: str = ""):
        if not day:
            raise HTTPException(400, "Indicá una jornada.")
        from . import jornadas_vista
        with db.connect() as c:
            run, dia, _ = jornada_vista(c, session[0], runId, day)
            if not dia:
                raise HTTPException(404)
            filas = jornadas_vista.cortes(c, run["id"], dia)
            stamp, data = filas[0]
            # No completar con ejecuciones de hoy: el cierre guardado es la evidencia de ese día.
            data = periodos.agregar(data, stamp, data.get("graphConfig") or settings.values(c, session[0]))
            if run["source"] == "iol":
                data = huecos.para_el_dibujo(c, data, stamp)
            return {"day": dia, "stamp": stamp, "data": {k: v for k, v in data.items() if k != "dayConfig"},
                    "stamps": jornadas_vista.marcas(filas), "storedStamps": [f.stamp for f in filas]}

    @app.get("/api/iol/now")
    def iol_now(symbol: str, after: str, session: Annotated[tuple[str, str], Depends(scoped_user)]):
        """El precio desde el último corte hasta ahora, solo para el dibujo (decisión 262)."""
        with db.connect() as c:
            if symbol not in {s for s, *_ in mercado.seguidas(c, session[0])}:
                raise HTTPException(404)
            try:
                return {"curve": mercado.despues_del_corte(c, symbol, after, datetime.now(ZONE))}
            except ValueError:
                raise HTTPException(400, "Fecha inválida.") from None

    @app.get("/api/iol/chart-techniques")
    def chart_techniques(symbol: str, strategy: str, day: str, stamp: str,
                         session: Annotated[tuple[str, str], Depends(scoped_user)], runId: str = ""):
        from . import grafico_tecnicas, jornadas_vista
        if not day:
            raise HTTPException(400, "Indicá una jornada.")
        if strategy not in cuentas.elegibles(simulacion=True):
            raise HTTPException(404)
        with db.connect() as c:
            if not runId and stamp == f"{day} 00:00" and day == datetime.now(ZONE).date().isoformat():
                # decisión 241: todavía no hay precios de hoy. Solo qué técnicas usa el autor, para los gráficos semanal, mensual y anual
                return {"techniques": grafico_tecnicas.declaradas(strategies.load(strategy), settings.values(c, session[0])),
                        "overlays": [], "oscillators": [], "missing": [], "savedConfig": True, "stamp": stamp}
            run, dia, _ = jornada_vista(c, session[0], runId, day)
            filas = jornadas_vista.cortes(c, run["id"], dia)
            if stamp not in jornadas_vista.marcas(filas):
                raise HTTPException(404, "No hay evidencia de ese corte.")
            exacta = filas[0].data if filas[0].stamp == stamp else c.scalar(sa.select(sim_cuts.c.data).where(sim_cuts.c.run_id == run["id"], sim_cuts.c.stamp == stamp))
            data = exacta or filas[0].data
            asset = next((a for a in data["assets"] if a["symbol"] == symbol), None)
            if asset is None:
                raise HTTPException(404, "Sin precios guardados para esa empresa.")
            config = data.get("graphConfig")
            if strategy != data.get("strategy"):
                comparada = comparadas.ultima(c, strategy, dia, run["id"])
                if comparada:
                    config = comparada.data.get("graphConfig")
                else:
                    config = None
            guardado = config is not None
            config = config if guardado else settings.values(c, session[0])
            if strategy == "elder" and strategy == data.get("strategy"):
                decisiones = data.get("decisions") if exacta else [d for d in data.get("dayDecisions", []) if d.get("stamp") == stamp[11:]]
                elegidas = [d["elder_comparacion"]["seleccionada"] for d in decisiones or []
                            if d["symbol"] == symbol and (d.get("elder_comparacion") or {}).get("seleccionada")]
                if elegidas:  # en compra y venta puede elegirse diferente; el detalle por intención está en el corte
                    config = {**config, "elder.oscilador": elegidas[-1]}
            if run["source"] == "iol" and strategy == data.get("strategy"):  # decisión 262: las barras con que decidió
                asset = {**asset, "minutes": mercado.por_minuto(c, symbol, stamp)}
            elif run["source"] != "iol" and precios_cada(c, run, stamp[:10]) < 5:  # decisión 268
                asset = {**asset, "minutes": dia_real.por_minuto(c, run["account_id"], symbol, stamp)}
        return {**grafico_tecnicas.preparar(strategies.load(strategy), config, asset, stamp),
                "savedConfig": guardado, "stamp": stamp}

    @app.get("/api/iol/decision-audit")
    def decision_audit(day: str, stamp: str, symbol: str, strategy: str,
                       session: Annotated[tuple[str, str], Depends(scoped_user)], runId: str = ""):
        """Evidencia original asociada exclusivamente a la rueda y cuenta solicitadas."""
        from . import auditoria_operativa
        if strategy not in cuentas.elegibles(simulacion=True):
            raise HTTPException(404, "Estrategia no disponible.")
        with db.connect() as c:
            run, dia, _ = jornada_vista(c, session[0], runId, day)
            if not run or not dia:
                raise HTTPException(404, "No hay una jornada guardada.")
            try:
                return auditoria_operativa.corte(c, run, dia, stamp, symbol, strategy)
            except ValueError as e:
                raise HTTPException(400, str(e)) from None

    @app.get("/api/simulation/audit")
    def simulation_audit(runId: str, session: Annotated[tuple[str, str], Depends(scoped_user)],
                         desde: str = "", hasta: str = ""):
        """Auditoría de la simulación seleccionada; nunca acepta la rueda real.
        La respuesta contiene importes simulados y se descarga a pedido.
        """
        from . import auditoria_operativa
        if not runId:
            raise HTTPException(400, "Indicá una simulación.")
        with db.connect() as c:
            run, _, _ = jornada_vista(c, session[0], runId)
            try:
                return auditoria_operativa.informe(c, run, desde, hasta)
            except ValueError as e:
                raise HTTPException(400, str(e)) from None

    @app.get("/api/iol/review")
    def iol_review(session: Annotated[tuple[str, str], Depends(scoped_user)], runId: str = "", day: str = ""):
        with db.connect() as c:
            run, dia, simulada = jornada_vista(c, session[0], runId, day)
            if not dia:
                return {"day": dia, "live": None, "comparison": None}
            return {"day": dia, "live": repaso.en_vivo(c, run, dia),
                    "comparison": expertos_sim.comparacion(c, simulada, dia) if simulada else repaso.leer(c, session[0], dia)}

    @app.post("/api/calibration/now")
    def calibration_now(session: Annotated[tuple[str, str], Depends(scoped_user)]):
        """«Hacer ahora»: la calibración que faltó, en el modo que se está mirando. La hace el motor."""
        with login_priority.request(db), exclusive(db, session[0]) as (c, _):
            que = (repaso.falta(c, session[0], datetime.now(ZONE)) if news.selected_mode(c, session[0]) == "real"
                   else expertos_sim.falta(c, session[0]))
            if not que:
                raise HTTPException(409, "No falta ninguna calibración.")
            reposo.pedir(c, session[0], que)
        return {"ok": True}

    @app.get("/api/iol/strategies")
    def iol_strategies(session: Annotated[tuple[str, str], Depends(scoped_user)], runId: str = "", day: str = ""):
        with db.connect() as c:
            run, dia, _ = jornada_vista(c, session[0], runId, day)
            if not dia:
                return []
            from . import jornadas_vista
            fila = jornadas_vista.ultimo(c, run["id"], dia)
            en_uso = fila.data.get("strategy") or strategies.label(strategies.active(c, session[0], real=run["source"] == "iol"))[0]
            return comparadas.resumen(c, run, dia, en_uso)

    @app.get("/api/iol/strategy")
    def iol_strategy(id: str, session: Annotated[tuple[str, str], Depends(scoped_user)], runId: str = "", day: str = ""):
        """La jornada según otra estrategia, solo para mirarla (decisión 144)."""
        if id not in cuentas.elegibles(simulacion=True):
            raise HTTPException(404, "Esa estrategia no está disponible.")
        with db.connect() as c:
            run, dia, _ = jornada_vista(c, session[0], runId, day)
            return comparadas.leer(c, id, dia or "-", run["id"] if run else "")

    @app.get("/api/iol/export")
    def iol_export(session: Annotated[tuple[str, str], Depends(scoped_user)], runId: str = "", day: str = "", strategy: str = ""):
        with db.connect() as c:
            run, dia, simulada = jornada_vista(c, session[0], runId, day)
            datos = repaso.archivo(c, session[0], run, dia, incluye_mercado=not simulada) if dia else None
            if datos and strategy:
                if strategy not in cuentas.elegibles(simulacion=True):
                    raise HTTPException(404, "Esa estrategia no está disponible.")
                datos["estrategia_visualizada"] = strategy
                actual = (datos.get("en_vivo") or {}).get("estrategia")
                if strategy != actual:
                    visto = comparadas.leer(c, strategy, dia, run["id"])
                    if not visto["stamp"]:
                        raise HTTPException(404, "No hay comparación guardada para ese autor y día.")
                    fila = comparadas.ultima(c, strategy, dia, run["id"])
                    config = fila.data.get("graphConfig") if fila else None
                    datos["parametros_tecnicos_guardados"] = config is not None
                    conf = config_corte.comparada(fila, visto["decisions"])
                    datos.update(repaso.parametros_del_archivo(conf, conf.en(fila.stamp[11:], settings.values(c, session[0])), not simulada))
                    datos["motores"] = {"nivel2.interprete": "mecanico", "nivel3.proponente": "mecanico"}
                    decisiones, ordenes = visto["decisions"], repaso.ordenes_sin_iol(visto["orders"], dia)
                    if not simulada:
                        decisiones, ordenes = repaso.sin_montos(decisiones), repaso.sin_montos(ordenes)
                    datos.update(decisiones=decisiones, proyecciones=visto["projections"], ordenes_simuladas=ordenes,
                                 estrategia_realizada=actual, en_vivo=None)
            if datos and simulada:
                datos |= {"fuente": "simulación", "dia_real": en_dias_reales(run, dia), "curva": run["curve"], "comparacion": expertos_sim.comparacion(c, simulada, dia)}
        if not datos:
            raise HTTPException(404, "Todavía no hay una jornada para descargar.")
        nombre = "simulacion" if simulada else "jornada"
        return JSONResponse(datos, headers={"Content-Disposition": f'attachment; filename="broker-{nombre}-{dia}.json"'})

    @app.get("/api/iol/excerpt")
    def iol_excerpt(symbol: str, strategy: str, session: Annotated[tuple[str, str], Depends(scoped_user)], runId: str = "", day: str = ""):
        """La jornada de una empresa según una estrategia, en texto para copiar (decisión 176)."""
        if strategy not in cuentas.elegibles(simulacion=True):
            raise HTTPException(404, "Esa estrategia no está disponible.")
        with db.connect() as c:
            run, dia, simulada = jornada_vista(c, session[0], runId, day)
            texto = porcion.texto(c, session[0], run, dia, symbol, strategy, real=not simulada) if dia else None
        if not texto:
            raise HTTPException(404, "Todavía no hay datos de esa empresa para copiar.")
        return {"text": texto}

    @app.get("/api/iol/calibration")
    def iol_calibration(strategy: str, session: Annotated[tuple[str, str], Depends(scoped_user)], runId: str = "", day: str = ""):
        """Lo mismo que «Copiar», de todas las empresas juntas (decisión 188)."""
        if strategy not in cuentas.elegibles(simulacion=True):
            raise HTTPException(404, "Esa estrategia no está disponible.")
        with db.connect() as c:
            run, dia, simulada = jornada_vista(c, session[0], runId, day)
            hecho = porcion.todas(c, session[0], run, dia, strategy, real=not simulada) if dia else None
        if not hecho:
            raise HTTPException(404, "Todavía no hay una jornada para copiar.")
        return {"day": dia, "text": hecho[0], "companies": hecho[1]}

    @app.get("/api/simulation/days")
    def recorded_days(session: Annotated[tuple[str, str], Depends(scoped_user)]):
        """Los días reales que se pueden simular (decisión 173)."""
        with db.connect() as c:
            return dia_real.disponibles(c, session[0])

    @app.post("/api/simulation/days")
    def bring_day(body: RecordedDay, session: Annotated[tuple[str, str], Depends(scoped_user)]):
        with transaction(db) as c:
            try:
                dia, simbolos, otros = dia_real.traer(c, session[0], body.model_dump())
            except ValueError as e:
                raise HTTPException(400, str(e)) from None
        return {"day": dia, "symbols": simbolos, "others": otros}

    @app.post("/api/simulation/start")
    def start_simulation(
        body: SimulationStart, session: Annotated[tuple[str, str], Depends(scoped_user)]
    ):
        account_id, _ = session
        real = datetime.now(ZONE)
        hour = clock_time.fromisoformat(body.clock)
        with login_priority.request(db), exclusive(db, account_id) as (c, row):
            if row["revision"] != body.revision:
                raise HTTPException(409)
            # decisión 76: cambiar la hora no exige pausar; la nueva rueda conserva la pausa o la marcha
            # decisión 79: no consulta a Ollama; el primer corte lo arma el motor
            # decisión 126: cada simulación nueva trae otra curva, salvo que se pida repetir la actual
            if body.day and body.day not in dia_real.dias(c, account_id, real):
                raise HTTPException(400, "Ese día no está grabado.")
            actual = active_run(c, account_id)
            repite = body.repeatCurve and actual and not actual.get("replay")
            curva = (actual.get("curve") or 0) if actual else 0
            run = start(c, account_id, hour, real, speed=body.speed, paused=bool(row["paused"]), one_day=body.oneDay,
                        **({"day": date.fromisoformat(body.day), "replay": True, "then_random": body.thenRandom} if body.day else {"curve": curva if repite else curva_nueva(curva)}))
            news.select_mode(c, account_id, "simulation")
            c.execute(
                state.update()
                .where(state.c.account_id == account_id)
                .values(revision=row["revision"] + 1)
            )
        return {"runId": run["id"]}

    @app.post("/api/control")
    def control(
        body: Control, session: Annotated[tuple[str, str], Depends(scoped_user)]
    ):
        account_id, _ = session
        with login_priority.request(db), exclusive(db, account_id) as (c, row):
            if row["revision"] != body.revision:
                raise HTTPException(409)
            if (
                not body.paused
                and row["paused"]
                and active_run(c, account_id)
                and not news.startup_authorized(c, account_id, datetime.now(ZONE))
            ):
                # I-040: la simulación no se reanuda sin confirmar el faltante de noticias.
                raise HTTPException(409, detail="news-startup")
            if body.paused != row["paused"]:
                run = active_run(c, account_id)
                if run and (body.paused or run.get("paused_at")):  # decisión 131: en pausa el reloj simulado también se detiene
                    real = datetime.now(ZONE)
                    hora = hora_visible(c, run, real) if body.paused else al_reanudar(c, run, real)
                    if hora is None and body.random:
                        hora = seguir_al_azar(c, run, real)
                    if hora is None:
                        raise HTTPException(409, detail="sin-mas-dias")  # decisión 173
                    fijar_reloj(c, run, real, hora, detenido=body.paused)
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
