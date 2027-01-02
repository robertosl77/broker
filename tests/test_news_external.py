"""Noticias pedidas a mano a otra IA (decisión 186): pedido, control de lo pegado y carga. Sin red ni cuota."""

import json
import socket
from datetime import timedelta

import pytest
from test_broker import login, now

from backend import news, news_external, news_queue
from backend.nivel3 import noticias
from backend.store import (
    events,
    news_attempts,
    news_graph_versions,
    news_research_tasks,
)

AT = now(16, 10, 0)


@pytest.fixture(autouse=True)
def enlaces(monkeypatch):
    """Todos los enlaces existen salvo los que cada prueba indique."""
    estados = {}
    monkeypatch.setattr(news_external, "PROBADOS", {})
    monkeypatch.setattr(news_external, "abrir", lambda f: next((r for k, r in estados.items() if k in f["url"]), "existe"))
    return estados


@pytest.fixture
def account(api, db):
    return login(api)


def respuesta(**cambios):
    return {
        "pattern": news_external.PATRON, "ai": "IA de prueba", "webSearch": True,
        "companies": [{"symbol": "EDN", "news": True}, {"symbol": "AAPL", "news": False}],
        "sources": [
            {"id": "f1", "title": "Suben las tarifas eléctricas", "url": "https://diario.com.ar/tarifas?utm_source=chatgpt.com", "publishedAt": "2026-12-15", "quote": "El aumento rige desde enero"},
            {"id": "f2", "title": "Balance de Edenor", "url": "https://otro.com.ar/balance", "publishedAt": "2026-12-14", "quote": "Edenor informó una ganancia"},
        ],
        "nodes": [
            {"id": "n1", "kind": "noticia", "label": "Aumento de tarifas", "detail": "Rige desde enero", "eventDate": "2026-12-15", "confirmation": "hecho", "sources": ["f1"]},
            {"id": "n2", "kind": "noticia", "label": "Balance positivo", "detail": "Ganancia trimestral", "eventDate": None, "confirmation": "declaracion", "sources": ["f2"]},
            {"id": "s1", "kind": "sector", "label": "Energía eléctrica", "detail": "Distribución"},
            {"id": "e1", "kind": "empresa", "symbol": "EDN", "label": "Edenor S.A.", "detail": "Distribuidora", "sources": ["f2"]},
        ],
        "edges": [
            {"from": "n1", "to": "s1", "label": "afecta", "sources": ["f1"]},
            {"from": "s1", "to": "e1", "label": "incluye"},
            {"from": "n2", "to": "e1", "label": "informa", "sources": ["f2"]},
        ],
        "impacts": [{"event": "n2", "affected": "e1", "direction": "positiva", "intensity": "media", "duration": "semanas", "sources": ["f2"]}],
        "corporateEvents": [], **cambios,
    }


def enviar(db, account, datos, guardar=False):
    return news_external.recibir(db, account, AT, datos if isinstance(datos, str) else json.dumps(datos), guardar)


def versiones(db):
    with db.connect() as c:
        return c.execute(news_graph_versions.select()).mappings().all()


def test_pedido_lleva_empresas_fecha_y_formato_sin_datos_de_la_cuenta(db, account):
    with db.connect() as c:
        texto = news_external.pedido(c, account, AT, 7, {"EDN"})
        with pytest.raises(ValueError):
            news_external.pedido(c, account, AT, 7, {"NOEXISTE"})
    assert "- EDN: Edenor" in texto and "PAMP" not in texto
    assert "del 2026-12-09 al 2026-12-16" in texto and '"webSearch": false' in texto
    assert account not in texto and "example.test" not in texto


def test_revisar_no_guarda_y_cargar_deja_registro_externo(db, account):
    r = enviar(db, account, "Acá está:\n```json\n" + json.dumps(respuesta()) + "\n```")
    assert r["ok"] and not r["saved"] and not versiones(db)
    assert r["summary"]["companies"] == [{"symbol": "EDN", "news": 2}] and r["summary"]["without"] == ["AAPL"]
    r = enviar(db, account, respuesta(), True)
    assert r["saved"] and r["summary"]["new"] == 2
    grafo = versiones(db)[0]["data"]
    assert grafo["provider"] == "EXTERNA" and "IA de prueba" in grafo["model"]
    assert {(f["origin"], f["ai"], f["linkCheck"], f["publishedAtBasis"]) for f in grafo["sources"]} == {("externa", "IA de prueba", "ok", "declared")}
    assert "https://diario.com.ar/tarifas" in {f["url"] for f in grafo["sources"]}
    with db.connect() as c:
        assert any("Carga manual con IA de prueba" in e["text"] for e in c.execute(events.select()).mappings())
        assert c.execute(news_attempts.select()).mappings().one()["slot"].startswith("externa:")
        # sin el período buscado no acredita cobertura: la confirmación de inicio (I-040) sigue pidiendo respuesta
        assert news.startup_state(c, account, AT)["requiresConfirmation"]
    # repetir la misma respuesta no crea otra versión
    assert not enviar(db, account, respuesta(), True)["saved"] and len(versiones(db)) == 1


def test_nivel_3_lee_lo_cargado(db, account):
    enviar(db, account, respuesta(), True)
    corte = "2099-01-01T10:00:00-03:00"
    with db.connect() as c:
        sub = noticias.reunir(c, account, "EDN", corte, {})
    assert {n["label"] for n in sub["nodes"]} == {"Edenor", "Balance positivo", "Energía eléctrica", "Aumento de tarifas"}


@pytest.mark.parametrize("texto,parte", [
    ("no pude", "no hay un JSON"),
    ('{"webSearch": true, "nodes": [{"id": "n1"', "cortada"),
    ('{"webSearch": true, nodes}', "escribió mal"),
    ('{"webSearch": false}', "no pudo buscar en internet"),
    ('{"exportedAt": "x", "graph": {}}', "que descarga Broker"),
    ('{"hola": 1}', "faltan las noticias o las fuentes"),
    ('{"nodes": [], "sources": []}', "no dice si la IA buscó"),
    ('{"webSearch": true, "nodes": [], "sources": []}', "Ninguna fuente sirve"),
])
def test_rechazos_en_palabras_simples(db, account, texto, parte):
    r = enviar(db, account, texto, True)
    assert not r["ok"] and parte in r["problem"] and r["fix"] and not versiones(db)


@pytest.mark.parametrize("cambio,motivo", [
    ({"publishedAt": None}, "no dice en qué fecha"),
    ({"publishedAt": "2026-12-20"}, "publicación futura"),
    ({"url": "https://diario.com.ar/"}, "portada"),
    ({"url": "https://www.google.com/search?q=x"}, "buscador"),
    ({"url": "tarifas"}, "enlace válido"),
    ({"publishedAt": "2025-01-10"}, "hace más de un año"),
])
def test_noticia_sin_fuente_valida_se_descarta_y_se_explica(db, account, cambio, motivo):
    datos = respuesta()
    datos["sources"][0].update(cambio)
    r = enviar(db, account, datos)
    assert r["ok"] and [x["title"] for x in r["summary"]["items"]] == ["Balance positivo"]
    assert any(motivo in d for d in r["summary"]["dropped"]) and motivo in r["fix"]


def test_enlaces_inventados(db, account, enlaces):
    enlaces["tarifas"] = "no_existe"
    r = enviar(db, account, respuesta())
    assert r["ok"] and [x["title"] for x in r["summary"]["items"]] == ["Balance positivo"]
    news_external.PROBADOS.clear()
    enlaces["balance"] = "sin_sitio"  # con internet, un sitio que no se encuentra es inventado
    r = enviar(db, account, respuesta(), True)
    assert not r["ok"] and "inventado" in r["problem"] and not versiones(db)


def test_enlace_que_no_se_puede_abrir_se_carga_marcado(db, account, enlaces):
    enlaces.update(tarifas="sin_acceso", balance="sin_sitio")  # sin internet no se acusa a la IA
    r = enviar(db, account, respuesta(), True)
    assert r["saved"] and r["summary"]["checked"] == 0
    assert {f["linkCheck"] for f in versiones(db)[0]["data"]["sources"]} == {"sin_comprobar"}


def test_no_abre_direcciones_de_la_red_local(monkeypatch):
    monkeypatch.undo()
    monkeypatch.setattr(socket, "getaddrinfo", lambda *a, **k: [(0, 0, 0, "", ("192.168.0.1", 443))])
    monkeypatch.setattr(news_external.requests, "get", lambda *a, **k: pytest.fail("no debe abrirse"))
    assert news_external.abrir({"url": "https://router.local/x", "title": "x"}) == "sin_acceso"


def test_la_pagina_tiene_que_hablar_de_la_noticia():
    fuente = {"title": "Suben las tarifas eléctricas en enero", "quote": "El aumento rige desde el primero de enero"}
    assert news_external._coincide("<p>El <b>aumento</b> rige desde el primero de enero.</p>", fuente)
    assert news_external._coincide("<title>Suben las tarifas el&eacute;ctricas en enero</title>", fuente)
    assert not news_external._coincide("<title>Portada</title>", fuente)


def test_api(api, db, account):
    assert "EDN" in api.get("/api/news/external").json()["companies"]
    assert api.get("/api/news/external?days=5").status_code == 400
    r = api.post("/api/news/external", json={"text": json.dumps(respuesta()), "save": True})
    assert r.status_code == 200 and r.json()["saved"]
    assert api.get("/api/status").json()["news"]["graph"]["provider"] == "EXTERNA"


# --- La carga manual cumple la actualización incremental (decisión 272) ---

CINCO = [("instrument", s) for s in news.research_universe()[1]]
HORA = 3_600_000


def ms(at):
    return int(at.timestamp() * 1000)


@pytest.fixture
def pendientes(db, account):
    """Como en la PC de Roberto: histórico completo y 7 rondas incrementales sin hacer, con la primera fallida."""
    corte = ms(AT - timedelta(days=2))
    news_queue.plan_historical(db, account, CINCO, corte - 30 * 86_400_000, corte, 30 * 86_400_000)
    with db.begin() as c:
        c.execute(news_graph_versions.insert().values(account_id=account, version=1, incorporated_at=corte,
                                                      data={k: [] for k in ("nodes", "edges", "impacts", "sources", "corporateEvents")}))
        c.execute(news_research_tasks.update().values(status="completed", completed_at=corte, graph_version=1))
    for i in range(7):
        news_queue.plan_incremental(db, account, CINCO, corte + i * HORA, corte + (i + 1) * HORA, HORA)
    with db.begin() as c:
        c.execute(news_research_tasks.update().where(news_research_tasks.c.flow == "incremental", news_research_tasks.c.window_start == corte)
                  .values(status="failed", retry_at=corte, error="cuota"))
    return corte


def buscadas(desde="2026-12-14", hasta="2026-12-16T09:50-03:00", simbolos=None, **cambios):
    return respuesta(period={"from": desde, "to": hasta},
                     companies=[{"symbol": s, "news": s == "EDN"} for s in simbolos or [k for _, k in CINCO]], **cambios)


def incremental(db, account):
    with db.connect() as c:
        return news_queue.research_progress(c, account, CINCO)["flows"]["incremental"]


def test_la_carga_manual_cumple_la_incremental(db, account, pendientes):
    antes = incremental(db, account)
    assert (antes["planned"], antes["completed"], antes["failed"]) == (35, 0, 5)
    r = enviar(db, account, buscadas())
    assert not r["saved"] and r["summary"]["incremental"]["missing"] == [] and incremental(db, account) == antes  # revisar no guarda
    r = enviar(db, account, buscadas(), True)
    assert r["saved"] and r["summary"]["incremental"]["missing"] == []
    hoy = incremental(db, account)
    assert hoy["remaining"] == 0 and hoy["percent"] == 100
    with db.connect() as c:
        # llega hasta que se copió el pedido, no hasta que se pegó la respuesta
        assert {news_queue.frontier(c, account, *s) for s in CINCO} == {ms(now(16, 9, 50))}
        assert news.startup_state(c, account, AT)["status"] == "complete"
        vista = news.public_state(c, account, AT)
    assert "fallida" not in vista["activity"]["detail"] and "pendiente" not in vista["activity"]["detail"]
    # la ronda siguiente arranca donde terminó la manual
    assert news_queue.plan_due_incremental(db, account, CINCO, ms(now(16, 11)), HORA, 30 * 86_400_000) == 5
    assert incremental(db, account)["missing"][0]["start"] == ms(now(16, 9, 50))


def test_solo_cumple_las_empresas_y_el_periodo_que_se_buscaron(db, account, pendientes):
    r = enviar(db, account, buscadas(simbolos=["EDN", "GGAL"]), True)
    assert set(r["summary"]["incremental"]["missing"]) == {"YPFD", "PAMP", "AAPL"} and incremental(db, account)["remaining"] == 21
    r = enviar(db, account, buscadas("2026-12-15"), True)  # empieza después de lo que falta
    assert not r["saved"] and "ya estaban" in r["problem"] and incremental(db, account)["remaining"] == 21
    r = enviar(db, account, buscadas(), True)  # las mismas noticias, ahora con el período completo
    assert r["saved"] and r["summary"]["new"] == 0 and incremental(db, account)["remaining"] == 0


def test_empresa_con_noticias_descartadas_no_cuenta_como_buscada(db, account, pendientes, enlaces):
    enlaces["balance"] = enlaces["tarifas"] = "existe"
    datos = buscadas()
    datos["companies"][1]["news"] = True  # GGAL: dice que encontró, pero no trae ninguna
    assert enviar(db, account, datos, True)["summary"]["incremental"]["missing"] == ["GGAL"]


def test_sin_periodo_carga_las_noticias_pero_no_cumple(db, account, pendientes):
    r = enviar(db, account, respuesta(), True)
    assert r["saved"] and not r["summary"]["incremental"]["period"] and incremental(db, account)["completed"] == 0


def test_buscar_y_no_encontrar_novedades_tambien_cumple(db, account, pendientes):
    vacia = {**buscadas(), **{k: [] for k in ("sources", "nodes", "edges", "impacts")}}
    vacia["companies"][0]["news"] = False
    r = enviar(db, account, vacia, True)
    assert r["saved"] and r["summary"]["news"] == 0 and incremental(db, account)["remaining"] == 0
    assert "no hay nada para cargar" in enviar(db, account, vacia, True)["problem"]


def test_no_toca_una_consulta_en_curso_ni_el_historico(db, account, pendientes):
    with db.begin() as c:
        c.execute(news_research_tasks.update().where(news_research_tasks.c.flow == "incremental", news_research_tasks.c.scope_key == "EDN",
                                                     news_research_tasks.c.window_start == pendientes)
                  .values(status="running", claim="x", claimed_at=news.time.time_ns() // 1_000_000))
        c.execute(news_research_tasks.update().where(news_research_tasks.c.flow == "historical", news_research_tasks.c.scope_key == "AAPL")
                  .values(status="pending", graph_version=None, completed_at=None))
    assert enviar(db, account, buscadas(), True)["summary"]["incremental"]["missing"] == ["EDN"]
    with db.connect() as c:
        progreso = news_queue.research_progress(c, account, CINCO)
        assert news_queue.frontier(c, account, "instrument", "AAPL") == pendientes + 7 * HORA  # sin histórico no se adelanta
    assert progreso["flows"]["historical"]["remaining"] == 1 and progreso["flows"]["incremental"]["running"] == 1


def test_pedido_desde_lo_pendiente(api, db, account, pendientes):
    with db.connect() as c:
        texto = news_external.pedido(c, account, AT, news_external.PENDIENTE)
    assert "del 2026-12-14 al 2026-12-16" in texto and '"from": "2026-12-14"' in texto and '"to": "2026-12-16T10:00-03:00"' in texto
    # Se preserva el helper histórico, no se presenta la cola IA como trabajo pendiente.
    assert api.get("/api/news/external").json()["pendingSince"] is None
    assert api.get("/api/news/external?days=0").status_code == 400


def test_pedido_desde_lo_pendiente_sin_incremental_empezada(api, db, account):
    assert api.get("/api/news/external").json()["pendingSince"] is None
    assert api.get("/api/news/external?days=0").status_code == 400
