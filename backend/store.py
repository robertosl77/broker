"""Persistencia de demostración aislada por cuenta Google."""

import os
import time
import uuid
from contextlib import contextmanager
from pathlib import Path

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from . import rapido
from .config import load_local_env

meta = sa.MetaData()
accounts = sa.Table(
    "broker_accounts",
    meta,
    sa.Column("id", sa.String(32), primary_key=True),
    sa.Column("google_sub", sa.String(255), nullable=False, unique=True),
    sa.Column("email", sa.String(254), nullable=False),
)
state = sa.Table(
    "broker_account_control",
    meta,
    sa.Column("account_id", sa.ForeignKey(accounts.c.id), primary_key=True),
    sa.Column("paused", sa.Boolean, nullable=False),
    sa.Column("revision", sa.Integer, nullable=False),
    sa.Column("heartbeat", sa.BigInteger),
)
snapshots = sa.Table(
    "broker_account_cuts",
    meta,
    sa.Column("account_id", sa.ForeignKey(accounts.c.id), primary_key=True),
    sa.Column("stamp", sa.String(16), primary_key=True),
    sa.Column("data", sa.JSON().with_variant(JSONB, "postgresql"), nullable=False),
)
sessions = sa.Table(
    "broker_account_sessions",
    meta,
    sa.Column("digest", sa.String(64), primary_key=True),
    sa.Column("account_id", sa.ForeignKey(accounts.c.id), nullable=False, index=True),
    sa.Column("expires", sa.BigInteger, nullable=False),
)
events = sa.Table(
    "broker_account_events",
    meta,
    sa.Column("id", sa.Integer, primary_key=True),
    sa.Column("account_id", sa.ForeignKey(accounts.c.id), nullable=False, index=True),
    sa.Column("at", sa.BigInteger, nullable=False),
    sa.Column("source", sa.String(32), nullable=False),
    sa.Column("text", sa.String(255), nullable=False),
)

# Nuevas tablas; el catálogo histórico de ejemplo queda intacto.
sim_runs = sa.Table(
    "broker_sim_runs",
    meta,
    sa.Column("id", sa.String(32), primary_key=True),
    sa.Column("account_id", sa.ForeignKey(accounts.c.id), nullable=False, index=True),
    sa.Column("real_anchor", sa.BigInteger, nullable=False),
    sa.Column("virtual_anchor", sa.BigInteger, nullable=False),
    # decisión 122: velocidad del reloj simulado (1 = tiempo real; 10 = un corte de 10 minutos por minuto)
    sa.Column("speed", sa.Integer, nullable=False, server_default="1"),
    # decisión 126: número de la curva simulada (0 = la que depende solo de la fecha)
    sa.Column("curve", sa.Integer, nullable=False, server_default="0"),
    # decisión 131: la simulación sigue día tras día. Primer día simulado, momento real en que se inició y, si está en pausa,
    # la hora simulada en que quedó detenida
    sa.Column("first_day", sa.String(10)),
    sa.Column("started_at", sa.BigInteger),
    sa.Column("paused_at", sa.BigInteger),
    # decisión 157: 1 = se detiene al terminar el día; 0 = sigue con el siguiente
    sa.Column("one_day", sa.Integer, nullable=False, server_default="0"),
    # decisión 173: 1 = recorre días reales ya grabados (dia_real.py) en lugar de una curva inventada
    sa.Column("replay", sa.Integer, nullable=False, server_default="0"),
    # decisión 209: al terminar los días reales sigue al azar desde ese día, con el número de `curve`; y lo ganado hasta ahí, en centavos
    sa.Column("random_from", sa.String(10)),
    # decisión 210: 1 = al terminar los días reales sigue al azar sin preguntar
    sa.Column("then_random", sa.Integer, nullable=False, server_default="0"),
    sa.Column("real_result", sa.BigInteger),
    # decisión 135: de dónde salen los precios. «simulado»: curva inventada; «iol»: precios reales con órdenes simuladas
    sa.Column("source", sa.String(12), nullable=False, server_default="simulado"),
    sa.Column("watched_stamp", sa.String(16), nullable=True),
)
sim_active = sa.Table(
    "broker_sim_active",
    meta,
    sa.Column("account_id", sa.ForeignKey(accounts.c.id), primary_key=True),
    sa.Column("run_id", sa.ForeignKey(sim_runs.c.id), nullable=False),
)
sim_cuts = sa.Table(
    "broker_sim_cuts",
    meta,
    sa.Column("run_id", sa.ForeignKey(sim_runs.c.id), primary_key=True),
    sa.Column("stamp", sa.String(16), primary_key=True),
    sa.Column("data", sa.JSON().with_variant(JSONB, "postgresql"), nullable=False),
)
# Proyección de auditoría del mismo log: evidencia compacta por corrida,
# independiente de los snapshots y de la retención del log central.
sim_audit = sa.Table(
    "broker_sim_audit",
    meta,
    sa.Column("id", sa.Integer, primary_key=True),
    sa.Column("run_id", sa.ForeignKey(sim_runs.c.id), nullable=False),
    sa.Column("stamp", sa.String(16), nullable=False),
    sa.Column("symbol", sa.String(16)),
    sa.Column("kind", sa.String(12), nullable=False),
    sa.Column("decision_id", sa.Integer),
    sa.Column("data", sa.JSON().with_variant(JSONB, "postgresql"), nullable=False),
    sa.Index("ix_sim_audit_run_stamp", "run_id", "stamp"),
)
# Evidencia prospectiva de las alternativas Elder, incluidas las descartadas.
elder_muestras = sa.Table(
    "broker_elder_muestras", meta,
    sa.Column("id", sa.Integer, primary_key=True),
    sa.Column("run_id", sa.ForeignKey(sim_runs.c.id), nullable=False),
    sa.Column("firma", sa.String(64), nullable=False),
    sa.Column("symbol", sa.String(16), nullable=False),
    sa.Column("lado", sa.String(8), nullable=False),
    sa.Column("oscilador", sa.String(24), nullable=False),
    sa.Column("corte", sa.String(32), nullable=False),
    sa.Column("hasta", sa.String(32), nullable=False),
    sa.Column("estado", sa.String(12), nullable=False),
    sa.Column("plan", sa.JSON, nullable=False),
    sa.Column("resuelta", sa.String(32)),
    sa.Column("neto", sa.BigInteger),
    sa.Column("factor", sa.Float),
    sa.Column("motivo", sa.String(32)),
    sa.UniqueConstraint("run_id", "firma", "symbol", "lado", "oscilador", "corte"),
    sa.Index("ix_elder_muestras_busqueda", "run_id", "firma", "symbol", "lado", "oscilador", "estado"),
    sa.Index("ix_elder_muestras_pendientes", "run_id", "estado", "hasta"),
)
sim_events = sa.Table(
    "broker_sim_events",
    meta,
    sa.Column("run_id", sa.ForeignKey(sim_runs.c.id), primary_key=True),
    sa.Column("key", sa.String(32), primary_key=True),
    sa.Column("phase", sa.String(20), nullable=False),
    sa.Column("planned", sa.String(5), nullable=False),
    sa.Column("actual", sa.String(5), nullable=False),
    sa.Column("status", sa.String(12), nullable=False),
    sa.Column("detail", sa.String(255), nullable=False),
)


# Conexión de cada cuenta con SU cuenta de IOL (decisión 135). Usuario y clave cifrados; solo lectura.
iol_accounts = sa.Table(
    "broker_iol_accounts",
    meta,
    sa.Column("account_id", sa.ForeignKey(accounts.c.id), primary_key=True),
    sa.Column("secret", sa.Text, nullable=False),
    sa.Column("paused", sa.Boolean, nullable=False),
    sa.Column("run_id", sa.ForeignKey(sim_runs.c.id)),  # la rueda con precios reales en curso
    sa.Column("status", sa.String(16), nullable=False),  # ok, sin_probar o el código del error
    sa.Column("detail", sa.String(255), nullable=False),
    sa.Column("synced_at", sa.BigInteger),
    sa.Column("portfolio", sa.JSON().with_variant(JSONB, "postgresql")),  # tenencias de IOL conciliadas en lotes
    sa.Column("revision", sa.Integer, nullable=False),  # cambia con la conexión: descarta sesiones viejas
)
# Opción de seguir en Broker los favoritos de IOL de esa cuenta (decisión 146).
iol_favorites = sa.Table(
    "broker_iol_favorites",
    meta,
    sa.Column("account_id", sa.ForeignKey(accounts.c.id), primary_key=True),
    sa.Column("active", sa.Boolean, nullable=False),
    sa.Column("checked_at", sa.BigInteger, nullable=False),
    sa.Column("notice", sa.String(255), nullable=False),
    sa.Column("rejected", sa.JSON().with_variant(JSONB, "postgresql"), nullable=False),  # los que no son acciones ni CEDEARs en pesos
)
# Precios de IOL. Son del mercado, no de una cuenta: una sola copia sirve a todas. Importes en centavos.
market_ticks = sa.Table(
    "broker_market_ticks",
    meta,
    sa.Column("symbol", sa.String(16), primary_key=True),
    sa.Column("day", sa.String(10), primary_key=True),
    sa.Column("second", sa.Integer, primary_key=True),  # segundos desde las 00:00 ART
    sa.Column("price", sa.Integer, nullable=False),
    sa.Column("volume", sa.BigInteger, nullable=False),  # acumulado del día
    sa.Column("open_price", sa.Integer),
    sa.Column("high_price", sa.Integer),  # máximo y mínimo del día hasta ese momento, según IOL (decisión 139)
    sa.Column("low_price", sa.Integer),
    sa.Column("path", sa.JSON),  # [[segundo, precio]]: mínimo y máximo de lo operado desde la cotización anterior (decisión 174)
)
# Cada operación que transmite IOL (decisión 174). La cantidad acumulada del día la identifica.
market_trades = sa.Table(
    "broker_market_trades",
    meta,
    sa.Column("symbol", sa.String(16), primary_key=True),
    sa.Column("day", sa.String(10), primary_key=True),
    sa.Column("volume", sa.BigInteger, primary_key=True, autoincrement=False),
    sa.Column("second", sa.Integer, nullable=False),
    sa.Column("price", sa.Integer, nullable=False),
    sa.Index("ix_market_trades_day_second", "day", "second"),
)
# Catálogo de empresas con precios reales y lista de partida de cada cuenta (decisiones 142 y 168, listas.py).
watchlist = sa.Table(
    "broker_watchlist",
    meta,
    sa.Column("symbol", sa.String(16), primary_key=True),
    sa.Column("name", sa.String(60), nullable=False),
    sa.Column("kind", sa.String(16), nullable=False),
    sa.Column("active", sa.Boolean, nullable=False),
    sa.Column("added_at", sa.BigInteger, nullable=False),
    sa.Column("position", sa.Integer, nullable=False),
)
# Las que sigue cada cuenta, en Real y en la simulación (decisión 168). Sin filas, rige la lista de partida.
account_companies = sa.Table(
    "broker_account_companies",
    meta,
    sa.Column("account_id", sa.ForeignKey(accounts.c.id), primary_key=True),
    sa.Column("mode", sa.String(12), primary_key=True),
    sa.Column("symbol", sa.String(16), primary_key=True),
    sa.Column("active", sa.Boolean, nullable=False),
    sa.Column("added_at", sa.BigInteger, nullable=False),
    sa.Column("position", sa.Integer, nullable=False),
)
# Las de la simulación: catálogo propio, con el precio del que parte su curva inventada (decisión 156).
sim_companies = sa.Table(
    "broker_sim_companies",
    meta,
    sa.Column("symbol", sa.String(16), primary_key=True),
    sa.Column("name", sa.String(60), nullable=False),
    sa.Column("kind", sa.String(16), nullable=False),
    sa.Column("start", sa.Integer, nullable=False),
    sa.Column("active", sa.Boolean, nullable=False),
    sa.Column("added_at", sa.BigInteger, nullable=False),
    sa.Column("position", sa.Integer, nullable=False),
)
# La jornada real o la simulación en curso según cada estrategia, corte a corte, para mirarla (decisiones 144, 156 y 168)
sim_strategy_cuts = sa.Table(
    "broker_sim_strategy_cuts",
    meta,
    sa.Column("run_id", sa.ForeignKey(sim_runs.c.id), primary_key=True),
    sa.Column("strategy_id", sa.String(64), primary_key=True),
    sa.Column("stamp", sa.String(16), primary_key=True),
    sa.Column("made_at", sa.BigInteger, nullable=False),
    sa.Column("data", sa.JSON().with_variant(JSONB, "postgresql"), nullable=False),
)
market_daily = sa.Table(
    "broker_market_daily",
    meta,
    sa.Column("symbol", sa.String(16), primary_key=True),
    sa.Column("day", sa.String(10), primary_key=True),
    sa.Column("close", sa.Integer, nullable=False),
    sa.Column("volume", sa.BigInteger, nullable=False),
    sa.Column("fetched", sa.String(10), nullable=False),  # día en que se pidió a IOL
    sa.Column("low", sa.Integer),  # decisión 285: el mínimo y el máximo del día; vacíos en lo guardado antes
    sa.Column("high", sa.Integer),
)
# Días reales que una cuenta trajo de otra PC con el archivo de «Descargar jornada», solo para simular (decisión 173). Van aparte de
# los precios que tomó este Broker: no entran en la jornada real ni en su calibración.
replay_days = sa.Table(
    "broker_replay_days",
    meta,
    sa.Column("account_id", sa.ForeignKey(accounts.c.id), primary_key=True),
    sa.Column("day", sa.String(10), primary_key=True),
    sa.Column("symbol", sa.String(16), primary_key=True),
    sa.Column("ticks", sa.JSON().with_variant(JSONB, "postgresql"), nullable=False),  # [[segundo, precio, volumen, apertura, máximo, mínimo]]
    sa.Column("daily", sa.JSON().with_variant(JSONB, "postgresql"), nullable=False),  # [[día, cierre, volumen]] anteriores a ese día
)
# El último mes real de cada empresa, traído de Yahoo al empezar a seguirla (decisión 195). Sirve a todas las cuentas y va aparte de lo que
# Broker toma de IOL: no entra en la jornada real que se guarda ni en su calibración.
imported_days = sa.Table(
    "broker_imported_days",
    meta,
    sa.Column("symbol", sa.String(16), primary_key=True),
    sa.Column("day", sa.String(10), primary_key=True),
    sa.Column("bars", sa.Integer, nullable=False),  # barras de 5 minutos con precio
    sa.Column("ticks", sa.JSON().with_variant(JSONB, "postgresql"), nullable=False),  # el formato de `replay_days`
    sa.Column("fetched_at", sa.BigInteger, nullable=False),
    sa.Column("step", sa.Integer, nullable=False, default=5, server_default="5"),  # decisión 268: cada cuántos minutos trae un precio
)
history_imports = sa.Table(
    "broker_history_imports",
    meta,
    sa.Column("symbol", sa.String(16), primary_key=True),
    sa.Column("status", sa.String(12), nullable=False),  # pendiente, ok, sin_datos o error
    sa.Column("detail", sa.String(255), nullable=False, default=""),
    sa.Column("at", sa.BigInteger, nullable=False),  # último intento
)
# Calibraciones pedidas o en marcha: el día de Real o el número de la simulación (decisión 270)
sim_strategy_states = sa.Table(  # decisión 281: por dónde va la comparación de cada estrategia, para retomarla al reabrir Broker
    "broker_sim_strategy_states",
    meta,
    sa.Column("run_id", sa.ForeignKey(sim_runs.c.id), primary_key=True),
    sa.Column("strategy_id", sa.String(64), primary_key=True),
    sa.Column("stamp", sa.String(16), nullable=False),
    sa.Column("data", sa.JSON().with_variant(JSONB, "postgresql"), nullable=False),
    sa.Column("memory", sa.LargeBinary, nullable=False),  # su base en memoria, comprimida
)
calibration_requests = sa.Table(
    "broker_calibration_requests",
    meta,
    sa.Column("account_id", sa.ForeignKey(accounts.c.id), primary_key=True),
    sa.Column("target", sa.String(40), primary_key=True),
    sa.Column("at", sa.BigInteger, nullable=False),
)
# Comparación de cierre: la jornada real de una cuenta recorrida por cada estrategia (calibración, decisiones 136 y 168)
account_reviews = sa.Table(
    "broker_account_reviews",
    meta,
    sa.Column("account_id", sa.ForeignKey(accounts.c.id), primary_key=True),
    sa.Column("day", sa.String(10), primary_key=True),
    sa.Column("created_at", sa.BigInteger, nullable=False),
    sa.Column("data", sa.JSON().with_variant(JSONB, "postgresql"), nullable=False),
)


def connect():
    load_local_env()
    url = (
        os.environ.get("BROKER_DEMO_DB")
        or "sqlite:///"
        + (Path(__file__).resolve().parents[1] / "broker-demo.db").as_posix()
    )
    # SQLite bloquea toda la base mientras un corte escribe; un corte con Ollama puede tardar más de un minuto.
    # WAL deja leer durante ese tiempo y la espera larga evita «database is locked» en las escrituras (decisión 76).
    args = {"timeout": 180} if url.startswith("sqlite") else {}
    db = sa.create_engine(url, pool_pre_ping=True, connect_args=args, **rapido.MOTOR)
    if db.dialect.name == "sqlite":

        @sa.event.listens_for(db, "connect")
        def foreign_keys(connection, _):
            connection.execute("PRAGMA foreign_keys=ON")
            if ":memory:" not in url and url not in ("sqlite://", "sqlite:///"):
                connection.execute("PRAGMA journal_mode=WAL")
                # decisión 310: con WAL alcanza para no dañar la base; no espera al disco en cada corte
                connection.execute("PRAGMA synchronous=NORMAL")

    return db


def audit(c, account_id, source, text):
    c.execute(
        events.insert().values(
            account_id=account_id, at=int(time.time()), source=source, text=text
        )
    )


def connect_insert(c):
    """El INSERT que admite «no repetir» en la base de esa conexión."""
    return sqlite_insert if c.dialect.name == "sqlite" else pg_insert


def database_problem(exc):
    """Clasificación segura: no publicar SQL, parámetros ni URL de conexión."""
    if isinstance(exc, sa.exc.TimeoutError):
        return "pool_timeout"
    original = getattr(exc, "orig", None)
    sqlite_code = getattr(original, "sqlite_errorcode", None)
    sqlstate = getattr(original, "sqlstate", None)
    if (isinstance(sqlite_code, int) and (sqlite_code & 255) in (5, 6)) or sqlstate in ("55P03", "57014", "40P01"):
        return "lock_timeout"
    return "database_unavailable"


@contextmanager
def transaction(db, *, lock_timeout_ms=None):
    # El límite corto es exclusivo de la sesión web; los cortes conservan su espera.
    if lock_timeout_ms is None:
        with db.begin() as c:
            if db.dialect.name == "sqlite":
                c.exec_driver_sql("BEGIN IMMEDIATE")
            yield c
        return
    with db.connect() as c:
        sqlite = db.dialect.name == "sqlite"
        if sqlite:
            previous = int(c.exec_driver_sql("PRAGMA busy_timeout").scalar_one())
            c.exec_driver_sql(f"PRAGMA busy_timeout={int(lock_timeout_ms)}")
            c.commit()
        try:
            with c.begin():
                if sqlite:
                    c.exec_driver_sql("BEGIN IMMEDIATE")
                elif db.dialect.name == "postgresql":
                    c.exec_driver_sql(f"SET LOCAL lock_timeout = '{int(lock_timeout_ms)}ms'")
                yield c
        finally:
            if sqlite and not c.invalidated:
                try:
                    c.exec_driver_sql(f"PRAGMA busy_timeout={previous}")
                    c.commit()
                except sa.exc.SQLAlchemyError:
                    # No devolver una conexión con una política alterada a la cola.
                    c.invalidate()


@contextmanager
def exclusive(db, account_id):
    # La pausa y el ciclo comparten el bloqueo de la misma cuenta.
    with transaction(db) as c:
        row = (
            c.execute(
                state.select().where(state.c.account_id == account_id).with_for_update()
            )
            .mappings()
            .one()
        )
        yield c, row


def initialize(db):
    # Las tablas antiguas no se borran ni se exponen a otras cuentas.
    meta.create_all(db)
    with transaction(db) as c:
        # bases creadas antes de las decisiones 122, 126 y 157: se agregan las columnas sin tocar las ruedas guardadas
        columnas = {col["name"] for col in sa.inspect(c).get_columns("broker_sim_runs")}
        for columna, inicial in (("speed", 1), ("curve", 0), ("one_day", 0), ("replay", 0), ("then_random", 0)):
            if columna not in columnas:
                c.execute(sa.text(f"ALTER TABLE broker_sim_runs ADD COLUMN {columna} INTEGER NOT NULL DEFAULT {inicial}"))
        # bases creadas antes de las decisiones 127 y 133: stop, meta y jugada de cada compra, y plazo de cada vigencia
        for tabla, columna, tipo in (("broker_sim_orders", "stop_price", "INTEGER"), ("broker_sim_lots", "stop_price", "INTEGER"),
                                     ("broker_sim_orders", "target_price", "INTEGER"), ("broker_sim_lots", "target_price", "INTEGER"),
                                     ("broker_sim_orders", "processed_minute", "INTEGER"), ("broker_sim_orders", "play", "VARCHAR(8)"), ("broker_sim_lots", "play", "VARCHAR(8)"),
                                     ("broker_sim_orders", "strategy", "VARCHAR(64)"),  # decisión 269
                                     ("broker_sim_orders", "switched", "INTEGER"),
                                     ("broker_sim_orders", "agreed_price", "INTEGER"), ("broker_sim_orders", "cancel_reason", "VARCHAR(255)"),  # decisión 298
                                     ("broker_sim_orders", "max_price", "INTEGER"),  # decisión 309
                                     ("broker_market_ticks", "high_price", "INTEGER"), ("broker_market_ticks", "low_price", "INTEGER"),
                                     ("broker_market_ticks", "path", "JSON"),
                                     ("broker_market_daily", "low", "INTEGER"), ("broker_market_daily", "high", "INTEGER"),
                                     ("broker_strategy_terms", "horizon", "VARCHAR(16) NOT NULL DEFAULT 'INTRADIA'"),
                                     ("broker_strategy_terms", "account_id", "VARCHAR(32)")):
            if columna not in {col["name"] for col in sa.inspect(c).get_columns(tabla)}:
                c.execute(sa.text(f"ALTER TABLE {tabla} ADD COLUMN {columna} {tipo}"))
        for columna, tipo in (("first_day", "VARCHAR(10)"), ("started_at", "BIGINT"), ("paused_at", "BIGINT"),  # decisión 131
                              ("random_from", "VARCHAR(10)"), ("real_result", "BIGINT"),  # decisión 209
                              ("watched_stamp", "VARCHAR(16)"),
                              ("source", "VARCHAR(12) NOT NULL DEFAULT 'simulado'")):  # decisión 135
            if columna not in columnas:
                c.execute(sa.text(f"ALTER TABLE broker_sim_runs ADD COLUMN {columna} {tipo}"))
        if "step" not in {col["name"] for col in sa.inspect(c).get_columns("broker_imported_days")}:  # decisión 268
            c.execute(sa.text("ALTER TABLE broker_imported_days ADD COLUMN step INTEGER NOT NULL DEFAULT 5"))
        # I-095 decisión 291: la calidad no se deduce de la fecha de una versión.
        # Una sola migración de los estados de perfiles antiguos; las versiones no se modifican.
        if "last_attempt" not in {col["name"] for col in sa.inspect(c).get_columns("broker_company_graphs")}:
            tipo = "JSONB" if c.dialect.name == "postgresql" else "JSON"
            c.execute(sa.text(f"ALTER TABLE broker_company_graphs ADD COLUMN last_attempt {tipo}"))
            from .company_graph_quality import incomplete
            for row in c.execute(sa.select(company_graphs.c.symbol, company_graphs.c.data)
                                 .where(company_graphs.c.status == "partial")).mappings().all():
                if incomplete(row["data"]):
                    c.execute(company_graphs.update().where(company_graphs.c.symbol == row["symbol"])
                              .values(status="incomplete", detail="Perfil inicial incompleto; corresponde volver a consultar las fuentes."))
        insert = sqlite_insert if c.dialect.name == "sqlite" else pg_insert
        c.execute(
            insert(news_platform)
            .values(id=1, status="pending", detail="Sin consultas registradas.", at=0)
            .on_conflict_do_nothing(index_elements=[news_platform.c.id])
        )
        from .scenario import ASSETS
        c.execute(insert(watchlist).on_conflict_do_nothing(index_elements=[watchlist.c.symbol]), [  # una archivada sigue archivada
            {"symbol": s, "name": n, "kind": k, "active": True, "added_at": 0, "position": i} for i, (s, n, k, _) in enumerate(ASSETS)])
        c.execute(insert(sim_companies).on_conflict_do_nothing(index_elements=[sim_companies.c.symbol]), [
            {"symbol": s, "name": n, "kind": k, "start": p, "active": True, "added_at": 0, "position": i} for i, (s, n, k, p) in enumerate(ASSETS)])


def migrate_legacy(c, account_id, subject):
    """Conservar los datos antiguos únicamente para el sub previamente registrado."""
    inspector = sa.inspect(c)
    names = {"broker_google_owner", "demo_control", "demo_cuts", "demo_events"}
    if not names.issubset(inspector.get_table_names()):
        return False
    old = sa.MetaData()
    owner, control, cuts, log = (
        sa.Table(name, old, autoload_with=c)
        for name in ("broker_google_owner", "demo_control", "demo_cuts", "demo_events")
    )
    if c.scalar(sa.select(owner.c.subject).where(owner.c.id == 1)) != subject:
        return False
    row = c.execute(control.select().where(control.c.id == 1)).mappings().first()
    if not row:
        return False
    c.execute(
        state.insert().values(
            account_id=account_id, paused=row["paused"], revision=row["revision"]
        )
    )
    for item in c.execute(cuts.select()).mappings():
        c.execute(
            snapshots.insert().values(
                account_id=account_id, stamp=item["stamp"], data=item["data"]
            )
        )
    for item in c.execute(log.select().order_by(log.c.id)).mappings():
        c.execute(
            events.insert().values(
                account_id=account_id,
                at=item["at"],
                source=item["source"],
                text=item["text"],
            )
        )
    return True


def register_account(c, subject, email):
    """Alta idempotente; el sub de Google es la identidad, no el correo."""
    from .scenario import historical

    insert = sqlite_insert if c.dialect.name == "sqlite" else pg_insert
    candidate = uuid.uuid4().hex
    c.execute(
        insert(accounts)
        .values(id=candidate, google_sub=subject, email=email)
        .on_conflict_do_nothing(index_elements=[accounts.c.google_sub])
    )
    account_id = c.scalar(
        sa.select(accounts.c.id)
        .where(accounts.c.google_sub == subject)
        .with_for_update()
    )
    c.execute(accounts.update().where(accounts.c.id == account_id).values(email=email))
    if account_id == candidate:
        if not migrate_legacy(c, account_id, subject):
            c.execute(
                state.insert().values(account_id=account_id, paused=True, revision=0)
            )
            for stamp, data in historical():
                c.execute(
                    snapshots.insert().values(
                        account_id=account_id, stamp=stamp, data=data
                    )
                )
        audit(c, account_id, "Sistema", "Cuenta inicializada")
    return account_id


# Gemini: configuración cifrada, último resultado real e historial de intentos.
news_config = sa.Table(
    "broker_news_config",
    meta,
    sa.Column("account_id", sa.ForeignKey(accounts.c.id), primary_key=True),
    sa.Column("secret", sa.Text, nullable=False),
)
news_graphs = sa.Table(
    "broker_news_graphs",
    meta,
    sa.Column("account_id", sa.ForeignKey(accounts.c.id), primary_key=True),
    sa.Column("data", sa.JSON().with_variant(JSONB, "postgresql"), nullable=False),
)
news_attempts = sa.Table(
    "broker_news_attempts",
    meta,
    sa.Column("account_id", sa.ForeignKey(accounts.c.id), primary_key=True),
    sa.Column("slot", sa.String(100), primary_key=True),
    sa.Column("at", sa.BigInteger, nullable=False),
    sa.Column("status", sa.String(12), nullable=False),
    sa.Column("detail", sa.String(255), nullable=False),
)

# Configuración administrativa y resultado de noticias común (el prompt no contiene datos de cuenta).
# Noticias de fuentes gratuitas, sin IA (decisión 255). Son públicas: valen para todas las cuentas que sigan esa empresa
free_news_notes = sa.Table(
    "broker_free_news_notes",
    meta,
    sa.Column("symbol", sa.String(24), primary_key=True),
    sa.Column("digest", sa.String(64), primary_key=True),
    sa.Column("source", sa.String(12), nullable=False),
    sa.Column("title", sa.String(300), nullable=False),
    sa.Column("medium", sa.String(80), nullable=False),
    sa.Column("url", sa.Text, nullable=False),
    sa.Column("summary", sa.Text, nullable=False),
    sa.Column("published_at", sa.BigInteger, nullable=False, index=True),
    sa.Column("found_at", sa.BigInteger, nullable=False),
)
free_news_runs = sa.Table(
    "broker_free_news_runs",
    meta,
    sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
    sa.Column("day", sa.String(10), nullable=False),
    sa.Column("source", sa.String(12), nullable=False),
    sa.Column("slot", sa.Integer, nullable=False),
    sa.Column("at", sa.BigInteger, nullable=False),
    sa.Column("status", sa.String(12), nullable=False),
    sa.Column("detail", sa.String(255), nullable=False),
    sa.Column("found", sa.Integer, nullable=False),
    sa.Column("new", sa.Integer, nullable=False),
    sa.Index("broker_free_news_runs_day", "day", "source"),
)
# Decisión 303: solicitudes extraordinarias y alcance real, sin modificar corridas antiguas.
free_news_requests = sa.Table(
    "broker_free_news_requests", meta,
    sa.Column("source", sa.String(12), primary_key=True),
    sa.Column("requested_at", sa.BigInteger, nullable=True),
)
free_news_run_details = sa.Table(
    "broker_free_news_run_details", meta,
    sa.Column("search_id", sa.Integer, primary_key=True),
    sa.Column("requested_from", sa.BigInteger, nullable=False),
    sa.Column("requested_to", sa.BigInteger, nullable=False),
    sa.Column("symbols", sa.JSON, nullable=False),
    sa.Column("parts", sa.JSON, nullable=False),
    sa.Column("finished_at", sa.BigInteger, nullable=True),
)
# decisión 260: qué búsqueda real cubrió cada horario de una simulación, y a qué hora simulada. Varias simulaciones comparten una misma.
free_news_sim_runs = sa.Table(
    "broker_free_news_sim_runs",
    meta,
    sa.Column("run_id", sa.String(32), primary_key=True),
    sa.Column("search_id", sa.Integer, primary_key=True),
    sa.Column("slot", sa.Integer, primary_key=True),
    sa.Column("minute", sa.Integer, nullable=False),
)
free_news_keys = sa.Table(
    "broker_free_news_keys",
    meta,
    sa.Column("source", sa.String(12), primary_key=True),
    sa.Column("name", sa.String(80), nullable=False),
    sa.Column("secret", sa.Text, nullable=False),
    sa.Column("updated_at", sa.BigInteger, nullable=False),
)
news_connections = sa.Table(
    "broker_news_connections",
    meta,
    sa.Column("id", sa.String(32), primary_key=True),
    sa.Column("name", sa.String(80), nullable=False),
    sa.Column("provider", sa.String(20), nullable=False),
    sa.Column("model", sa.String(100), nullable=False),
    sa.Column("secret", sa.Text, nullable=False),
    sa.Column("priority", sa.Integer, nullable=False),
    sa.Column("active", sa.Boolean, nullable=False),
    sa.Column("status", sa.String(24), nullable=False),
    sa.Column("detail", sa.String(200), nullable=False),
    sa.Column("retry_at", sa.BigInteger, nullable=False),
    sa.Column("revision", sa.Integer, nullable=False),
)
news_platform = sa.Table(
    "broker_news_platform",
    meta,
    sa.Column("id", sa.Integer, primary_key=True),
    sa.Column("status", sa.String(12), nullable=False),
    sa.Column("detail", sa.String(255), nullable=False),
    sa.Column("at", sa.BigInteger, nullable=False),
    sa.Column("claim", sa.String(32)),
    sa.Column("data", sa.JSON().with_variant(JSONB, "postgresql")),
)


# Grafo e incidencias propios de cada cuenta. No se importa el antiguo grafo común.
news_account_state = sa.Table(
    "broker_news_account_state",
    meta,
    sa.Column("account_id", sa.ForeignKey(accounts.c.id), primary_key=True),
    sa.Column("status", sa.String(12), nullable=False),
    sa.Column("detail", sa.String(255), nullable=False),
    sa.Column("at", sa.BigInteger, nullable=False),
    sa.Column("data", sa.JSON().with_variant(JSONB, "postgresql")),
)


# Instantáneas inmutables por cuenta; no certifican cobertura de investigación.
news_graph_versions = sa.Table(
    "broker_news_graph_versions",
    meta,
    sa.Column("account_id", sa.ForeignKey(accounts.c.id), primary_key=True),
    sa.Column("version", sa.Integer, primary_key=True),
    sa.Column("incorporated_at", sa.BigInteger, nullable=False),
    sa.Column("data", sa.JSON().with_variant(JSONB, "postgresql"), nullable=False),
)


# Cola de investigación por cuenta y ventana; independiente de los intentos de agenda.
news_research_tasks = sa.Table(
    "broker_news_research_tasks",
    meta,
    sa.Column("account_id", sa.ForeignKey(accounts.c.id), primary_key=True),
    sa.Column("flow", sa.String(16), primary_key=True),
    sa.Column("scope_kind", sa.String(24), primary_key=True),
    sa.Column("scope_key", sa.String(255), primary_key=True),
    sa.Column("window_start", sa.BigInteger, primary_key=True),
    sa.Column("window_end", sa.BigInteger, primary_key=True),
    sa.Column("status", sa.String(16), nullable=False, server_default="pending"),
    sa.Column("attempts", sa.Integer, nullable=False, server_default="0"),
    sa.Column("claim", sa.String(32)),
    sa.Column("claimed_at", sa.BigInteger),
    sa.Column("retry_at", sa.BigInteger),
    sa.Column("completed_at", sa.BigInteger),
    sa.Column("error", sa.Text),
    sa.Column("graph_version", sa.Integer),
    sa.CheckConstraint("flow IN ('historical', 'incremental')"),
    sa.CheckConstraint("status IN ('pending', 'running', 'completed', 'failed')"),
    sa.CheckConstraint("window_end > window_start"),
    sa.CheckConstraint("attempts >= 0"),
    sa.ForeignKeyConstraint(
        ["account_id", "graph_version"],
        ["broker_news_graph_versions.account_id", "broker_news_graph_versions.version"],
    ),
)
sa.Index("broker_news_research_pending_idx", news_research_tasks.c.account_id,
         news_research_tasks.c.flow, news_research_tasks.c.status,
         news_research_tasks.c.retry_at)


# Ajustes globales del grafo de noticias (decisión 35); tabla nueva, no altera las existentes.
sim_orders = sa.Table(
    "broker_sim_orders",
    meta,
    sa.Column("id", sa.Integer, primary_key=True),
    sa.Column("run_id", sa.ForeignKey(sim_runs.c.id), nullable=False, index=True),
    sa.Column("account_id", sa.ForeignKey(accounts.c.id), nullable=False, index=True),
    sa.Column("symbol", sa.String(16), nullable=False),
    sa.Column("side", sa.String(8), nullable=False),
    sa.Column("kind", sa.String(12), nullable=False),
    sa.Column("limit_price", sa.Integer, nullable=True),
    sa.Column("qty", sa.Integer, nullable=False),
    sa.Column("filled_qty", sa.Integer, nullable=False),
    sa.Column("reserved", sa.Integer, nullable=False),
    sa.Column("state", sa.String(12), nullable=False),
    sa.Column("lot_id", sa.Integer, nullable=True),
    sa.Column("decision_id", sa.Integer, nullable=True),
    sa.Column("created_stamp", sa.String(16), nullable=False),
    sa.Column("created_index", sa.Integer, nullable=False),
    sa.Column("processed_index", sa.Integer, nullable=False),
    sa.Column("processed_minute", sa.Integer, nullable=True),  # decisión 261: minutos desde la apertura, si se mira minuto a minuto
    sa.Column("stop_price", sa.Integer, nullable=True),  # decisión 127: solo estrategias que venden en el stop
    sa.Column("target_price", sa.Integer, nullable=True),  # decisión 133: meta fijada al comprar
    sa.Column("play", sa.String(8), nullable=True),  # decisión 133: con qué estrategia de Aziz se compró (E1, E5…)
    sa.Column("strategy", sa.String(64), nullable=True),  # decisión 269: el autor que la decidió; el de una compra cuida ese lote
    sa.Column("switched", sa.Integer, nullable=True),  # decisión 269: 1 si se canceló por cambiar de estrategia
    sa.Column("agreed_price", sa.Integer, nullable=True),  # decisión 298: precio de una compra al decidirla, aunque sea inmediata
    sa.Column("cancel_reason", sa.String(255), nullable=True),  # decisión 298: hora y motivo, si la canceló el nivel 4 al ejecutarla
    sa.Column("max_price", sa.Integer, nullable=True),  # decisión 309: hasta qué precio la compra cubría las comisiones
)
sim_lots = sa.Table(
    "broker_sim_lots",
    meta,
    sa.Column("id", sa.Integer, primary_key=True),
    sa.Column("run_id", sa.ForeignKey(sim_runs.c.id), nullable=False, index=True),
    sa.Column("symbol", sa.String(16), nullable=False),
    sa.Column("qty", sa.Integer, nullable=False),
    sa.Column("qty_remaining", sa.Integer, nullable=False),
    sa.Column("cost_remaining", sa.Integer, nullable=False),
    sa.Column("state", sa.String(20), nullable=False),
    sa.Column("order_id", sa.Integer, nullable=False),
    sa.Column("opened_stamp", sa.String(16), nullable=False),
    sa.Column("stop_price", sa.Integer, nullable=True),
    sa.Column("target_price", sa.Integer, nullable=True),
    sa.Column("play", sa.String(8), nullable=True),
)
sim_fills = sa.Table(
    "broker_sim_fills",
    meta,
    sa.Column("id", sa.Integer, primary_key=True),
    sa.Column("run_id", sa.ForeignKey(sim_runs.c.id), nullable=False, index=True),
    sa.Column("order_id", sa.Integer, nullable=False, index=True),
    sa.Column("stamp", sa.String(16), nullable=False),
    sa.Column("bar", sa.Integer, nullable=False),
    sa.Column("side", sa.String(8), nullable=False),
    sa.Column("qty", sa.Integer, nullable=False),
    sa.Column("price", sa.Integer, nullable=False),
    sa.Column("fee", sa.Integer, nullable=False),
)
# decisión 150: qué operación de IOL hecha a mano cumplió una propuesta de Broker, y cuántas de esas unidades ya vendió el titular
iol_links = sa.Table(
    "broker_iol_links",
    meta,
    sa.Column("id", sa.Integer, primary_key=True),
    sa.Column("run_id", sa.ForeignKey(sim_runs.c.id), nullable=False, index=True),
    sa.Column("order_id", sa.Integer, nullable=False),
    sa.Column("iol_id", sa.String(40), nullable=False),
    sa.Column("qty", sa.Integer, nullable=False),
    sa.Column("sold", sa.Integer, nullable=False),
    sa.Column("price", sa.Integer, nullable=False),
    sa.Column("stamp", sa.String(16), nullable=False),
)
# I-029 / decisión 106: una orden que reemplaza a otra (cancelación + nueva orden por el remanente), mismo objetivo
sim_replacements = sa.Table(
    "broker_sim_replacements",
    meta,
    sa.Column("id", sa.Integer, primary_key=True),
    sa.Column("run_id", sa.ForeignKey(sim_runs.c.id), nullable=False, index=True),
    sa.Column("order_id", sa.Integer, nullable=False, unique=True),
    sa.Column("replaces_id", sa.Integer, nullable=False, unique=True),
    sa.Column("stamp", sa.String(16), nullable=False),
)
settings = sa.Table(
    "broker_settings",
    meta,
    sa.Column("key", sa.String(80), primary_key=True),
    sa.Column("value", sa.JSON().with_variant(JSONB, "postgresql"), nullable=True),
    sa.Column("updated_at", sa.BigInteger, nullable=False),
    sa.Column("updated_by", sa.ForeignKey(accounts.c.id), nullable=False),
)
# preferencias de operación de cada usuario (decisión 78); los parámetros del sistema siguen en broker_settings
account_settings = sa.Table(
    "broker_account_settings",
    meta,
    sa.Column("account_id", sa.ForeignKey(accounts.c.id), primary_key=True),
    sa.Column("key", sa.String(80), primary_key=True),
    sa.Column("value", sa.JSON().with_variant(JSONB, "postgresql"), nullable=True),
    sa.Column("updated_at", sa.BigInteger, nullable=False),
)
strategy_terms = sa.Table(
    "broker_strategy_terms",
    meta,
    sa.Column("id", sa.Integer, primary_key=True),
    sa.Column("strategy_id", sa.String(64), nullable=False),
    sa.Column("version", sa.String(32), nullable=True),
    sa.Column("horizon", sa.String(16), nullable=False, server_default="INTRADIA"),  # decisión 127
    sa.Column("start_at", sa.BigInteger, nullable=False),
    sa.Column("end_at", sa.BigInteger, nullable=True),
    sa.Column("changed_by", sa.ForeignKey(accounts.c.id), nullable=False),
    # decisión 168: de qué cuenta es. Sin cuenta, la que regía para todas: vale para quien todavía no eligió la suya
    sa.Column("account_id", sa.ForeignKey(accounts.c.id), nullable=True),
)
central_log = sa.Table(
    "broker_central_log",
    meta,
    sa.Column("id", sa.Integer, primary_key=True),
    sa.Column("account_id", sa.ForeignKey(accounts.c.id), nullable=False, index=True),
    sa.Column("at", sa.BigInteger, nullable=False),
    sa.Column("day", sa.String(10), nullable=False, index=True),
    sa.Column("cut", sa.String(32), nullable=True),
    sa.Column("mode", sa.String(12), nullable=False),
    sa.Column("level", sa.String(12), nullable=False),
    sa.Column("component", sa.String(40), nullable=False),
    sa.Column("technique", sa.String(40), nullable=True),
    sa.Column("symbol", sa.String(16), nullable=True),
    sa.Column("kind", sa.String(16), nullable=False),
    sa.Column("result", sa.String(16), nullable=True),
    sa.Column("severity", sa.String(12), nullable=True),
    sa.Column("followup", sa.String(12), nullable=True),
    sa.Column("code", sa.String(40), nullable=True),
    sa.Column("reason", sa.String(255), nullable=True),
    sa.Column("strategy", sa.String(64), nullable=True),
    sa.Column("strategy_version", sa.String(32), nullable=True),
    sa.Column("origin_id", sa.Integer, nullable=True, index=True),
    sa.Column("detail", sa.JSON().with_variant(JSONB, "postgresql"), nullable=True),
)
news_settings = sa.Table(
    "broker_news_settings", meta,
    sa.Column("key", sa.String(40), primary_key=True),
    sa.Column("value", sa.BigInteger, nullable=False),
    sa.Column("updated_at", sa.BigInteger, nullable=False),
    sa.Column("updated_by", sa.ForeignKey(accounts.c.id)),
)


# Registro append-only de eventos corporativos: cada cambio de estado es una fila nueva.
news_corporate_events = sa.Table(
    "broker_news_corporate_events", meta,
    sa.Column("account_id", sa.ForeignKey(accounts.c.id), primary_key=True),
    sa.Column("identity", sa.String(40), primary_key=True),
    sa.Column("seq", sa.Integer, primary_key=True),
    sa.Column("at", sa.BigInteger, nullable=False),
    sa.Column("status", sa.String(12), nullable=False),
    sa.Column("instrument", sa.String(32), nullable=False),
    sa.Column("kind", sa.String(16), nullable=False),
    sa.Column("factor", sa.String(32), nullable=False),
    sa.Column("announcement_date", sa.String(10), nullable=False),
    sa.Column("effective_date", sa.String(10), nullable=False),
    sa.Column("graph_version", sa.Integer),
    sa.Column("verification", sa.JSON().with_variant(JSONB, "postgresql")),
    sa.Column("sources", sa.JSON().with_variant(JSONB, "postgresql")),
    sa.CheckConstraint("status IN ('pending', 'verified', 'conflict', 'unresolved')"),
)


news_startup_confirmations = sa.Table(
    "broker_news_startup_confirmations", meta,
    sa.Column("id", sa.String(32), primary_key=True),
    sa.Column("account_id", sa.ForeignKey(accounts.c.id), nullable=False),
    sa.Column("session_day", sa.String(10), nullable=False),
    sa.Column("at", sa.BigInteger, nullable=False),
    sa.Column("decision", sa.String(16), nullable=False),
    sa.Column("missing", sa.JSON().with_variant(JSONB, "postgresql"), nullable=False),
    sa.CheckConstraint("decision IN ('continue', 'stop', 'recovered')"),
)
sa.Index("broker_news_startup_account_day_idx",
         news_startup_confirmations.c.account_id,
         news_startup_confirmations.c.session_day)


if __name__ == "__main__":
    initialize(connect())

# I-095: conocimiento público, compartido; sin cartera, cuenta ni precios.
company_graphs = sa.Table(
    "broker_company_graphs", meta,
    sa.Column("symbol", sa.String(16), primary_key=True),
    sa.Column("name", sa.String(60), nullable=False),
    sa.Column("kind", sa.String(16), nullable=False),
    sa.Column("status", sa.String(16), nullable=False),
    sa.Column("requested_at", sa.BigInteger, nullable=False),
    sa.Column("started_at", sa.BigInteger),
    sa.Column("lease", sa.String(32)),
    sa.Column("updated_at", sa.BigInteger),
    sa.Column("detail", sa.String(255), nullable=False, server_default=""),
    sa.Column("version", sa.Integer, nullable=False, server_default="0"),
    sa.Column("data", sa.JSON().with_variant(JSONB, "postgresql")),
    sa.Column("last_attempt", sa.JSON().with_variant(JSONB, "postgresql")),
    sa.Index("ix_company_graphs_queue", "status", "requested_at"),
)
company_graph_versions = sa.Table(
    "broker_company_graph_versions", meta,
    sa.Column("symbol", sa.ForeignKey(company_graphs.c.symbol), primary_key=True),
    sa.Column("version", sa.Integer, primary_key=True),
    sa.Column("incorporated_at", sa.BigInteger, nullable=False),
    sa.Column("data", sa.JSON().with_variant(JSONB, "postgresql"), nullable=False),
)

# Registro global de la tarea de agenda; no contiene información de cuentas ni cotizaciones.
company_graph_renewals = sa.Table(
    "broker_company_graph_renewals", meta,
    sa.Column("day", sa.String(10), primary_key=True),
    sa.Column("checked_at", sa.BigInteger, nullable=False),
    sa.Column("queued", sa.Integer, nullable=False, server_default="0"),
)

# Credenciales futuras de fuentes empresariales, separadas de las claves de noticias.
company_source_keys = sa.Table(
    "broker_company_source_keys", meta,
    sa.Column("provider", sa.String(32), primary_key=True),
    sa.Column("name", sa.String(60), nullable=False),
    sa.Column("secret", sa.Text, nullable=False),
    sa.Column("updated_at", sa.BigInteger, nullable=False),
)
