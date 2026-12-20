"""Parámetros de funcionamiento editables desde la aplicación (decisión 46, #38).

Cada parámetro se declara una sola vez acá: clave, texto, unidad, tipo y valor inicial. El valor inicial es
None cuando las bases no definen uno: mientras falte, los controles de Python lo informan y no operan.
Los valores marcados ESTIMADO los pidió el titular como punto de partida y se ajustan desde la pantalla.
El delta mínimo no está acá: pertenece a la estrategia (I-034) y se declara en su JSON."""

import re
import time

import sqlalchemy as sa

from .store import account_settings, transaction
from .store import settings as table

# clave, texto, unidad, tipo, valor inicial, ayuda
DEFINITIONS = [
    ("nivel3.cantidad_maxima_compra", "Cantidad máxima por compra", "unidades", "int", 1,
     "Valor inicial acordado: una unidad por operación (corte y empresa), no por día. Python ajusta lo propuesto a este máximo."),
    ("nivel3.comision_compra_pct", "Costo de compra", "% del monto", "float", 0.6655,
     "ESTIMADO, a verificar con IOL: comisión Gold 0,5 % + derechos de mercado 0,05 %, más IVA 21 % (coincide con la tabla aportada por el titular, decisión 72)."),
    ("nivel3.comision_venta_pct", "Costo de venta", "% del monto", "float", 0.6655,
     "ESTIMADO, a verificar con IOL: igual que la compra. No modela la bonificación intradiaria de IOL (0 %) para la venta en el día de lo comprado ese día: pendiente de validación (decisión 72)."),
    ("nivel3.ganancia_minima_compra", "Ganancia neta mínima para comprar", "centavos por acción", "int", 5000,
     "ESTIMADO: 50 pesos por acción, valor declarado por el titular (decisiones 70 y 87). Una compra se veta si la ganancia esperada, ya descontados los costos de compra y venta, no es positiva o no llega a este mínimo por acción. Con 0 alcanza con que sea positiva. Si la estrategia declara su propio delta, rige el mayor."),
    ("nivel3.horizonte_intradia", "Operar en el horizonte intradiario", "sí / no", "bool", True,
     "Inicialmente es el único horizonte habilitado para operar; los demás están deshabilitados."),
    ("simulador.capital_inicial", "Capital inicial de la simulación", "centavos", "int", 10_000_000,
     "Saldo con el que arranca cada rueda simulada: 100.000 pesos, confirmado por el titular (decisión 74)."),
    ("simulador.participacion_volumen_pct", "Parte del volumen de una barra que se puede ejecutar", "% del volumen", "float", 10,
     "ESTIMADO. Limita cuánto de una orden se ejecuta en cada barra de 5 minutos; con una unidad por orden casi nunca hay ejecución parcial."),
    ("nivel4.espera_apertura_min", "Espera tras la apertura antes de decidir", "minutos", "int", 10,
     "ESTIMADO (decisión 79). Al abrir el mercado no hay historia del día: hasta que pase este tiempo los cortes solo observan. Con 10 minutos el primer corte con decisiones es el de las 10:40."),
    # Noticias (decisión 81): antes se configuraban dentro del grafo de noticias
    ("noticias.frecuencia_incremental_min", "Frecuencia de la actualización incremental", "minutos", "range:5:1440", 60,
     "Cada cuánto se buscan noticias nuevas, una vez terminado el histórico y dentro del horario configurado (todos los días; entre 5 y 1440)."),
    ("noticias.hora_inicio_incremental", "Desde", "hora ART", "time", "09:30",
     "Inicio diario de la actualización incremental según el reloj simulado o real seleccionado, incluidos fines de semana y feriados. Si ambas horas son iguales, funciona las 24 horas."),
    ("noticias.hora_fin_incremental", "Hasta", "hora ART", "time", "16:30",
     "Fin diario de la actualización incremental según el reloj seleccionado (no inicia consultas nuevas a partir de esta hora). Si es anterior al inicio, el rango atraviesa la medianoche."),
    ("noticias.si_faltan", "Si faltan noticias del día anterior", "preguntar / esperar / operar", "choice:preguntar|esperar|operar", "preguntar",
     "«preguntar»: Broker no opera y te pide confirmar cada jornada (I-040). «esperar»: no opera hasta que termine la carga, sin preguntar. «operar»: opera con las noticias disponibles, sin preguntar."),
    ("noticias.elementos_por_empresa", "Noticias por empresa en cada análisis", "elementos del grafo", "range:5:60", 25,
     "ESTIMADO (decisión 100). Cuántos elementos del grafo de noticias (hechos, sectores y entidades relacionadas) recibe la IA por empresa y corte: primero lo más cercano a la empresa. No borra conocimiento: el resto se informa como omitido. Más elementos, consultas más largas."),
    # Ollama (decisión 75, #55): dirección y modelo configurables para pasar de la PC a la VM sin tocar código
    ("nivel2.interprete", "Intérprete del nivel 2", "prueba / ollama / gemini", "choice:prueba|ollama|gemini", "prueba",
     "Motor que proyecta el precio. «gemini»: la conexión de IA de abajo (la misma de las noticias); «ollama»: modelo local; «prueba»: sin IA (no estima objetivos). Si el motor falla, el corte se interrumpe (I-040)."),
    ("nivel3.proponente", "Quién propone en el nivel 3", "prueba / ollama / gemini", "choice:prueba|ollama|gemini", "prueba",
     "Motor que propone comprar, vender o esperar. Mismas opciones que el nivel 2; Python siempre controla y puede vetar. Si el motor falla, el corte se interrumpe (I-040)."),
    ("ollama.url", "Dirección de Ollama", "URL", "url", "http://127.0.0.1:11434",
     "En la misma PC que Broker es http://127.0.0.1:11434. En la VM o en otro equipo, su dirección."),
    ("ollama.modelo", "Modelo de Ollama", "nombre", "model", None,
     "Nombre exacto como figura en «ollama list», por ejemplo el que se elija según la PC. Sin definir, el intérprete ollama no opera."),
    ("ollama.tiempo_maximo_s", "Tiempo máximo por consulta a Ollama", "segundos", "int", 120,
     "ESTIMADO. Pasado ese tiempo la consulta se da por fallida (incidencia crítica). Ajustar al medir en la PC."),
    ("ollama.contexto", "Contexto de Ollama", "tokens", "int", 8192,
     "ESTIMADO. Cuánto texto entra en cada consulta (técnicas, curva y reglas). Más contexto usa más memoria de video."),
]
BY_KEY = {d[0]: d for d in DEFINITIONS}
# decisión 78: lo que cada usuario decide para su operación. El resto es del sistema: solo el dueño
# (administrador) lo ve y lo cambia, y rige para todos.
USUARIO = ("nivel3.cantidad_maxima_compra", "nivel3.horizonte_intradia", "nivel3.ganancia_minima_compra", "simulador.capital_inicial", "noticias.si_faltan")


def scope(key):
    return "usuario" if key in USUARIO else "sistema"


def _coerce(kind, value):
    if kind == "time":
        if not isinstance(value, str) or not re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", value):
            raise ValueError("Se esperaba una hora válida en formato HH:MM (00:00 a 23:59).")
        return value
    if value is None:
        return None
    if kind == "bool":
        if isinstance(value, bool):
            return value
        raise ValueError("Se esperaba sí o no.")
    if kind == "int":
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            raise ValueError("Se esperaba un entero mayor o igual a cero.")
        return value
    if kind == "float":
        if isinstance(value, bool) or not isinstance(value, (int, float)) or value < 0 or value > 100:
            raise ValueError("Se esperaba un porcentaje entre 0 y 100.")
        return float(value)
    if kind.startswith("range:"):
        low, high = (int(x) for x in kind.split(":")[1:])
        if isinstance(value, bool) or not isinstance(value, int) or not low <= value <= high:
            raise ValueError(f"Se esperaba un entero entre {low} y {high}.")
        return value
    if kind.startswith("choice:"):
        if value not in kind[7:].split("|"):
            raise ValueError("Opción inválida.")
        return value
    if kind == "url":
        if not isinstance(value, str) or not re.fullmatch(r"https?://[A-Za-z0-9.\-]+(:\d{1,5})?/?", value.strip()):
            raise ValueError("Se esperaba una dirección como http://127.0.0.1:11434.")
        return value.strip().rstrip("/")
    if kind == "model":
        if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9._:/\-]{1,100}", value.strip()):
            raise ValueError("Nombre de modelo inválido.")
        return value.strip()
    raise ValueError("Tipo desconocido.")


def values(c, account_id=None):
    """Parámetros vigentes. Con `account_id`, las preferencias de ese usuario reemplazan a las generales."""
    saved = {r.key: r.value for r in c.execute(sa.select(table.c.key, table.c.value))}
    if account_id:
        saved.update({r.key: r.value for r in c.execute(sa.select(account_settings.c.key, account_settings.c.value).where(
            account_settings.c.account_id == account_id, account_settings.c.key.in_(USUARIO)))})
    return {key: saved[key] if key in saved else default for key, _, _, _, default, _ in DEFINITIONS}


def get(c, key, account_id=None):
    if key not in BY_KEY:
        raise KeyError(key)
    return values(c, account_id)[key]


def state(c, account_id=None, admin=False):
    """Lo que ve cada uno: el dueño, todo; un usuario común, solo sus preferencias."""
    current = values(c, account_id)
    return [{"key": k, "label": label, "unit": unit, "type": kind, "value": current[k], "scope": scope(k),
             "default": default, "help": help_} for k, label, unit, kind, default, help_ in DEFINITIONS
            if admin or scope(k) == "usuario"]


def save(db, account, key, value, is_admin):
    """Sistema: solo el administrador. Preferencia de usuario: cada uno la suya. `None` = sin definir."""
    if key not in BY_KEY:
        raise KeyError(key)
    value = _coerce(BY_KEY[key][3], value)
    now = time.time_ns() // 1_000_000
    if scope(key) == "usuario":
        with transaction(db) as c:
            updated = c.execute(account_settings.update().where(
                account_settings.c.account_id == account, account_settings.c.key == key).values(
                value=value, updated_at=now)).rowcount
            if not updated:
                c.execute(account_settings.insert().values(account_id=account, key=key, value=value, updated_at=now))
        return value
    with transaction(db) as c:
        if not is_admin(c, account):
            raise PermissionError
        updated = c.execute(table.update().where(table.c.key == key).values(
            value=value, updated_at=now, updated_by=account)).rowcount
        if not updated:
            c.execute(table.insert().values(key=key, value=value, updated_at=now, updated_by=account))
    return value
