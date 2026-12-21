"""Ollama en el nivel 2 (decisión 75): parámetros, cliente y contrato, sin un Ollama real. Datos ficticios."""

import json

import pytest
import requests
from test_nivel1 import CORTE, INSTRUMENTO, datos
from test_nivel2 import cierres, solicitud

from backend import central_log as log
from backend import ollama_cliente, settings, store
from backend.nivel2 import interprete as interp
from backend.nivel2.proyector import proyectar
from backend.store import accounts


@pytest.fixture
def acc(db):
    store.initialize(db)
    with db.begin() as c:
        c.execute(accounts.insert().values(id="acc1", google_sub="acc1", email="a@example.test"))
    # estos casos revisan el corte de las 10:30; la espera tras la apertura tiene su propio caso (decisión 79)
    settings.save(db, "acc1", "nivel4.espera_apertura_min", 0, lambda *_: True)
    return "acc1"


def usar_ollama(db, acc, monkeypatch, respuesta):
    monkeypatch.setattr(settings, "values", lambda c, account_id=None, _v=settings.values: {
        **_v(c, account_id), "nivel2.interprete": "ollama", "ollama.modelo": "modelo-prueba"})
    llamadas = []

    def chat(config, sistema, usuario, esquema):
        llamadas.append((config, sistema, usuario, esquema))
        if isinstance(respuesta, Exception):
            raise respuesta
        return respuesta, {"modelo": config["ollama.modelo"], "segundos": 1.5, "tokens": {}}
    monkeypatch.setattr(ollama_cliente, "chat", chat)
    return llamadas


def escenario(objetivo=9.5, **extra):
    """Como responde el modelo: en pesos (1000 centavos = 10 pesos)."""
    return {"id": "p", "principal": True, "direccion": "ALCISTA",
            "recorrido_temporal": [{"hora": CORTE, "precio": 10.0, "tipo": "CORTE"}],
            "objetivo_precio": objetivo, "momento_objetivo": None, "incertidumbre": "media",
            "fundamentos": ["medias móviles"], "invalidacion": ["cierre bajo 950"], **extra}


def test_parametros_de_ollama_se_validan():
    assert settings._coerce("url", "http://192.168.0.10:11434/") == "http://192.168.0.10:11434"
    assert settings._coerce("model", " qwen-x:7b ") == "qwen-x:7b"
    assert settings._coerce("choice:prueba|ollama", "ollama") == "ollama"
    for kind, valor in (("url", "file:///etc"), ("url", "http://a b"), ("model", "a;rm"), ("choice:prueba|ollama", "x")):
        with pytest.raises(ValueError):
            settings._coerce(kind, valor)


def test_proyeccion_con_ollama_cumple_el_contrato_y_deja_tiempos(db, acc, monkeypatch):
    llamadas = usar_ollama(db, acc, monkeypatch, {"estado": "COMPLETO", "motivo": None, "escenarios": [escenario()]})
    with db.begin() as c:
        r = proyectar(c, acc, solicitud(datos(cierres(), ultimo=1000)), day="2026-12-18", mode="simulacion")
        reg = log.query(c, acc, level="2", kind="RESULTADO")[-1]
    assert r["estado"] == "COMPLETO" and r["interprete"]["nombre"] == "ollama"
    assert r["escenarios"][0]["objetivo_precio"] == 950 and r["escenarios"][0]["referencias_evidencia"]
    assert reg["detail"]["ollama"]["segundos"] == 1.5
    _, sistema, usuario, esquema = llamadas[0]
    assert "PESOS" in sistema and "Sin objetivo defendible" in sistema  # reglas de Murphy (PR3) incluidas
    assert usuario["intencion"] == "COMPRA" and usuario["tecnicas"] and esquema["required"]
    assert usuario["ultimo"]["precio"] == 10.0  # al modelo se le habla en pesos
    assert r["escenarios"][0]["recorrido_temporal"][0]["precio"] == 1000  # y vuelve a centavos


def test_falla_de_ollama_es_incidencia_critica(db, acc, monkeypatch):
    usar_ollama(db, acc, monkeypatch, ollama_cliente.OllamaError("No se pudo conectar con Ollama."))
    with db.begin() as c:
        r = proyectar(c, acc, solicitud(datos(cierres(), ultimo=1000)), day="2026-12-18", mode="simulacion")
        inc = log.query(c, acc, kind="INCIDENCIA", level="2")
    assert r["estado"] == "ERROR" and inc[0]["severity"] == "CRITICA" and inc[0]["code"] == "INTERPRETE_FALLO"


def test_objetivo_en_pesos_en_vez_de_centavos_se_rechaza(db, acc, monkeypatch):
    usar_ollama(db, acc, monkeypatch, {"estado": "COMPLETO", "motivo": None, "escenarios": [escenario(objetivo=1)]})
    with db.begin() as c:
        r = proyectar(c, acc, solicitud(datos(cierres(), ultimo=1000)), day="2026-12-18", mode="simulacion")
    assert r["estado"] == "ERROR" and "unidades" in r["motivo"]


def test_dos_escenarios_principales_los_rechaza_el_validador(db, acc, monkeypatch):
    usar_ollama(db, acc, monkeypatch, {"estado": "COMPLETO", "motivo": None,
                                       "escenarios": [escenario(), escenario(id="q")]})
    with db.begin() as c:
        r = proyectar(c, acc, solicitud(datos(cierres(), ultimo=1000)), day="2026-12-18", mode="simulacion")
    assert r["estado"] == "ERROR" and "principal" in r["motivo"]


class Respuesta:
    def __init__(self, status, cuerpo):
        self.status_code, self._cuerpo = status, cuerpo

    def json(self):
        if isinstance(self._cuerpo, Exception):
            raise self._cuerpo
        return self._cuerpo


def test_cliente_arma_la_consulta_y_explica_los_errores():
    config = {"ollama.url": "http://127.0.0.1:11434", "ollama.modelo": "m", "ollama.tiempo_maximo_s": 5}
    vistos = {}

    def post(url, json, timeout):
        vistos.update(url=url, body=json, timeout=timeout)
        return Respuesta(200, {"message": {"content": '{"a": 1}'}, "eval_count": 3})
    out, meta = ollama_cliente.chat(config, "s", {"x": 1}, {"type": "object"}, post=post)
    assert out == {"a": 1} and meta["modelo"] == "m" and meta["tokens"]["salida"] == 3
    assert vistos["url"].endswith("/api/chat") and vistos["timeout"] == 5
    assert vistos["body"]["stream"] is False and vistos["body"]["options"]["temperature"] == 0
    assert vistos["body"]["think"] is False and vistos["body"]["options"]["num_ctx"] == 8192
    assert json.loads(vistos["body"]["messages"][1]["content"]) == {"x": 1}
    casos = [
        ({**config, "ollama.modelo": None}, lambda **k: None, "sin definir"),
        (config, lambda *a, **k: Respuesta(404, {}), "ollama pull m"),
        (config, lambda *a, **k: Respuesta(200, {"message": {"content": "no es json"}}), "JSON"),
        (config, lambda *a, **k: (_ for _ in ()).throw(requests.Timeout()), "5 s"),
        (config, lambda *a, **k: (_ for _ in ()).throw(requests.ConnectionError()), "conectar"),
    ]
    for cfg, post, texto in casos:
        with pytest.raises(ollama_cliente.OllamaError, match=texto):
            ollama_cliente.chat(cfg, "s", {}, {}, post=post)


def test_sin_tecnicas_no_consulta_a_ollama():
    def chat(*a):
        raise AssertionError("no debía consultar")
    r = interp.ollama({"intencion": "VENTA", "horizonte": "INTRADIA", "corte": CORTE, "instrumento": INSTRUMENTO,
                       "ultimo": {"precio": 1000}, "tecnicas": [], "config": {}}, chat=chat)
    assert r["estado"] == "INDETERMINADO"


def test_modelo_sin_razonamiento_reintenta_una_vez_sin_think():
    config = {"ollama.modelo": "m"}
    cuerpos = []

    def post(url, json, timeout):
        cuerpos.append(dict(json))
        if "think" in json:
            r = Respuesta(400, {})
            r.text = '{"error":"model does not support thinking"}'
            return r
        return Respuesta(200, {"message": {"content": "{}"}})
    out, _ = ollama_cliente.chat(config, "s", {}, {}, post=post)
    assert out == {} and len(cuerpos) == 2 and "think" not in cuerpos[1]


def test_las_consultas_a_ollama_se_hacen_antes_de_bloquear_la_base(db, acc, monkeypatch):
    """Decisión 77: con SQLite la transacción del corte bloquea la base; Ollama tarda. Se precalcula antes."""
    from datetime import datetime, time

    from backend import simulation
    from backend.nivel2.proyector import PRECALCULADAS
    from backend.store import state
    from backend.worker import ZONE, preparar, tick

    llamadas = usar_ollama(db, acc, monkeypatch, None)
    def chat(config, sistema, usuario, esquema):
        llamadas.append(usuario["instrumento"]["simbolo"])
        p = usuario["ultimo"]["precio"]
        return ({"estado": "COMPLETO", "motivo": None, "escenarios": [escenario(objetivo=p, recorrido_temporal=[{"hora": usuario["corte"], "precio": p, "tipo": "CORTE"}])]},
                {"modelo": "m", "segundos": 1, "tokens": {}})
    monkeypatch.setattr(ollama_cliente, "chat", chat)
    real = datetime(2026, 12, 18, 13, 0, tzinfo=ZONE)
    cache = simulation.precalcular(db, acc, "2026-12-18 10:30")
    assert len(cache) == 5 and len(llamadas) == 5
    token = PRECALCULADAS.set(cache)
    try:
        with db.begin() as c:
            simulation.start(c, acc, time(10, 30), real, day=datetime(2026, 12, 18).date())
            c.execute(state.insert().values(account_id=acc, paused=False, revision=0))
    finally:
        PRECALCULADAS.reset(token)
    assert len(llamadas) == 5  # dentro de la transacción no se consultó a Ollama
    # el motor: prepara el corte siguiente fuera de la transacción y lo usa en tick
    later = datetime(2026, 12, 18, 13, 10, tzinfo=ZONE)
    preparado = preparar(db, later, acc)
    antes = len(llamadas)
    assert preparado and antes > 5
    token = PRECALCULADAS.set(preparado)
    try:
        tick(db, later, acc)
    finally:
        PRECALCULADAS.reset(token)
    assert len(llamadas) == antes  # el corte usó lo precalculado: ninguna consulta con la base bloqueada


def test_latido_de_todas_las_cuentas_en_hilo_propio(db, acc):
    """Con Ollama una cuenta puede tardar minutos en preparar su corte: las demás no deben quedar «Sin señal»."""
    import time as reloj

    from backend import worker
    from backend.store import state
    with db.begin() as c:
        c.execute(accounts.insert().values(id="acc2", google_sub="acc2", email="b@example.test"))
        c.execute(state.insert().values(account_id=acc, paused=False, revision=0))
        c.execute(state.insert().values(account_id="acc2", paused=False, revision=0))
    worker.latir_siempre(db, cada=60)
    for _ in range(50):
        with db.connect() as c:
            latidos = c.execute(state.select().with_only_columns(state.c.heartbeat)).scalars().all()
        if all(latidos):
            break
        reloj.sleep(0.05)
    assert len(latidos) == 2 and all(latidos)
