"""Noticias en la decisión (decisión 100, #28/#29): el nivel 3 reúne el subgrafo de la empresa y el nivel 2 con IA
lo recibe junto a las técnicas. Sin IA real ni noticias reales: datos ficticios."""

import json
from datetime import datetime

import pytest
from test_nivel1 import CORTE, INSTRUMENTO, datos
from test_nivel3 import CARTERA, CONFIG

from backend import central_log as log
from backend import ollama_cliente, settings, store, strategies
from backend.nivel3 import noticias
from backend.nivel4 import autorizador
from backend.store import accounts, news_graph_versions

CORTE_MS = int(datetime.fromisoformat(CORTE).timestamp() * 1000)
CONFIG_IA = {**CONFIG, "nivel2.interprete": "ollama", "nivel3.proponente": "prueba", "ollama.modelo": "m"}


def grafo():
    def n(i, label, kind="noticia", **extra):
        return {"id": i, "label": label, "kind": kind, "detail": "Detalle " + label, "sources": [0], **extra}
    return {
        "nodes": [
            n("co", "Edenor S.A.", "empresa"), n("sec", "Sector eléctrico", "sector"),
            n("d1", "Edenor amplía su red", eventDate="2026-12-16", confirmation="hecho"),
            n("i1", "Nueva tarifa eléctrica", eventDate="2026-12-10", confirmation="declaracion"),
            n("viejo", "Hecho de hace dos años", eventDate="2024-10-01"),
            n("vencido", "Medida vencida", eventDate="2026-11-01", validTo="2026-11-30"),
        ],
        "edges": [
            {"from": "co", "to": "sec", "label": "pertenece a", "sources": [0]},
            {"from": "d1", "to": "co", "label": "afecta", "sources": [0]},
            {"from": "i1", "to": "sec", "label": "regula", "sources": [0]},
            {"from": "viejo", "to": "co", "label": "afecta", "sources": [0]},
            {"from": "vencido", "to": "co", "label": "afecta", "sources": [0]},
        ],
        "impacts": [{"event": "i1", "affected": "sec", "direction": "positiva", "intensity": None,
                     "duration": None, "sources": [0]}],
        "sources": [{"title": "Diario ficticio", "url": "https://example.test/a", "publishedAt": "2026-12-16"}],
    }


@pytest.fixture
def acc(db):
    store.initialize(db)
    with db.begin() as c:
        c.execute(accounts.insert().values(id="acc1", google_sub="acc1", email="a@example.test"))
    return "acc1"


def version(db, acc, at, data=None):
    with db.begin() as c:
        c.execute(news_graph_versions.insert().values(account_id=acc, version=1, incorporated_at=at,
                                                      data=data or grafo()))


def modelo(monkeypatch):
    llamadas = []

    def chat(config, sistema, usuario, esquema):
        llamadas.append((sistema, usuario))
        p = usuario["ultimo"]["precio"]
        return {"estado": "COMPLETO", "motivo": "ok", "escenarios": [{
            "id": "p", "principal": True, "direccion": "ALCISTA",
            "recorrido_temporal": [{"hora": CORTE, "precio": p, "tipo": "CORTE"},
                                   {"hora": "2026-12-18T15:00:00-03:00", "precio": p * 1.5, "tipo": "EXTREMO"}],
            "objetivo_precio": p, "momento_objetivo": None, "incertidumbre": "media",
            "fundamentos": ["n1"], "invalidacion": []}]}, {"modelo": "m", "segundos": 1.0, "tokens": {}}
    monkeypatch.setattr(ollama_cliente, "chat", chat)
    return llamadas


def decidir(db, acc, config=CONFIG_IA):
    with db.begin() as c:
        return autorizador.autorizar(c, acc, intencion="COMPRA", instrumento=INSTRUMENTO, corte=CORTE,
                               datos=datos([100 + i for i in range(60)], ultimo=1000), cartera=CARTERA,
                               estrategia=strategies.load("murphy"), config=config,
                               day="2026-12-18", mode="simulacion")


def test_compacto_directo_indirecto_sin_urls_ni_hechos_viejos(db, acc):
    version(db, acc, CORTE_MS - 1000)
    with db.connect() as c:
        compacto, ref = noticias.preparar(c, acc, "EDN", CORTE, CONFIG_IA, ahora_ms=CORTE_MS + 10**9)
    por = {h["descripcion"].split(" — ")[0]: h for h in compacto["hechos"]}
    assert set(por) == {"Edenor amplía su red", "Nueva tarifa eléctrica"}
    assert por["Edenor amplía su red"]["alcance"] == "directo"
    assert por["Nueva tarifa eléctrica"]["alcance"] == "indirecto"
    assert compacto["impactos_estimados"][0]["direccion"] == "positiva"
    assert compacto["entidades_relacionadas"] == [{"nombre": "Sector eléctrico", "tipo": "sector", "pasos": 1}]
    assert "https://" not in json.dumps(compacto)  # al modelo no le van enlaces, solo cuántas fuentes y la fecha
    assert compacto["cobertura"] == "parcial" and compacto["limitaciones"]
    assert ref["version_grafo"] == 1 and ref["hechos"] == 2 and ref["huella"]


def test_no_usa_una_version_incorporada_despues_del_corte(db, acc):
    version(db, acc, CORTE_MS + 1000)
    with db.connect() as c:
        compacto, ref = noticias.preparar(c, acc, "EDN", CORTE, CONFIG_IA, ahora_ms=CORTE_MS + 10**9)
    assert compacto["version_grafo"] is None and compacto["hechos"] == [] and ref["hechos"] == 0


def test_el_nivel_2_con_ia_recibe_las_noticias_y_la_decision_registra_la_version(db, acc, monkeypatch):
    version(db, acc, CORTE_MS - 1000)
    for clave in ("nivel2.interprete", "ollama.modelo"):  # el nivel 2 lee sus parámetros de la base
        settings.save(db, acc, clave, CONFIG_IA[clave], lambda *_: True)
    llamadas = modelo(monkeypatch)
    r = decidir(db, acc)
    assert llamadas, r
    sistema, usuario = llamadas[0]
    assert "Noticias:" in sistema and len(usuario["noticias"]["hechos"]) == 2
    assert r["proyeccion"]["noticias"]["version_grafo"] == 1 and r["proyeccion"]["noticias"]["hechos"] == 2
    with db.connect() as c:
        n2 = log.query(c, acc, level="2")
    assert n2[0]["detail"]["noticias"]["version_grafo"] == 1


def test_el_interprete_de_prueba_no_lee_noticias(db, acc, monkeypatch):
    version(db, acc, CORTE_MS - 1000)
    monkeypatch.setattr(noticias, "preparar", lambda *a, **k: pytest.fail("no corresponde"))
    r = decidir(db, acc, config={**CONFIG, "nivel3.proponente": "prueba"})
    assert r["proyeccion"]["noticias"] is None


def test_el_corte_muestra_el_titulo_de_la_noticia_citada():
    from backend.panel_simulado import _con_titulos, _noticias
    proy = {"fundamentos": ["Media 20 arriba", "n2 sugiere suba", "n9 sin título", "recesión técnica (n12)."],
            "noticias": {"titulos": {"n2": "Nueva tarifa"}, "hechos": 2, "cobertura": "parcial", "version_grafo": 3}}
    # una cita entre paréntesis a una noticia que no se envió se quita (no le dice nada al usuario)
    assert _con_titulos(proy) == ["Media 20 arriba", "«Nueva tarifa» sugiere suba", "n9 sin título", "recesión técnica."]
    assert _noticias(proy) == {"hechos": 2, "cobertura": "parcial", "version": 3}


def test_exportar_corte_trae_nivel_2_y_3_sin_configuracion(db, acc, monkeypatch):
    from scripts.exportar_corte import exportar
    version(db, acc, CORTE_MS - 1000)
    for clave in ("nivel2.interprete", "ollama.modelo"):
        settings.save(db, acc, clave, CONFIG_IA[clave], lambda *_: True)
    modelo(monkeypatch)
    decidir(db, acc)
    with db.connect() as c:
        datos = exportar(c, "EDN", "11:20")
    d = datos["decisiones"][0]
    assert d["nivel3"]["intencion"] == "COMPRA" and "configuracion" not in d["nivel3"]
    assert d["nivel2"]["escenarios"][0]["principal"] and d["nivel2"]["noticias"]["version_grafo"] == 1
