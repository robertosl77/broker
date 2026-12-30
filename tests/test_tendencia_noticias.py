"""Tendencia de noticias y noticia exigida por Aziz (decisión 187). Noticias ficticias, sin IA."""

from datetime import datetime

import pytest
from test_aziz import ABCD, AZIZ, CONFIG, DIA, MURPHY, datos, hora
from test_nivel3_noticias import acc  # noqa: F401

from backend import panel_simulado
from backend.nivel3 import tendencia_noticias as tn
from backend.nivel4 import autorizador
from backend.store import news_graph_versions, sim_runs

CORTE = hora(len(ABCD) - 1)
MS = int(datetime.fromisoformat(CORTE).timestamp() * 1000)


@pytest.fixture(autouse=True)
def reloj(monkeypatch):
    monkeypatch.setattr(tn.time, "time", lambda: MS / 1000 + 10**6)


def grafo(*noticias, empresa="Edenor S.A."):
    """noticias: (título, sentido, publicada[, cambios])"""
    nodos, impactos, fuentes = [{"id": "co", "label": empresa, "kind": "empresa", "sources": []}], [], []
    for i, (titulo, sentido, publicada, *mas) in enumerate(noticias):
        cambios = mas[0] if mas else {}
        fuentes.append({"title": "Diario", "url": f"https://example.test/{i}", "publishedAt": publicada, **cambios.get("fuente", {})})
        nodos.append({"id": f"h{i}", "label": titulo, "kind": "noticia", "sources": [i], "confirmation": "hecho",
                      **{k: v for k, v in cambios.items() if k != "fuente"}})
        impactos.append({"event": f"h{i}", "affected": "co", "direction": sentido, "sources": [i]})
    return {"nodes": nodos, "edges": [], "impacts": impactos, "sources": fuentes}


def guardar(db, acc, data, version=1, antes=1000):  # noqa: F811
    with db.begin() as c:
        c.execute(news_graph_versions.insert().values(account_id=acc, version=version, incorporated_at=MS - antes, data=data))


def tendencia(db, acc, simbolo="EDN", corte=CORTE):  # noqa: F811
    with db.connect() as c:
        return tn.vigente(c, acc, simbolo, corte)


def test_dice_a_favor_o_en_contra_segun_la_ultima_noticia(db, acc):  # noqa: F811
    assert tendencia(db, acc)["estado"] == "SIN_INFORMACION"  # todavía no hay grafo
    guardar(db, acc, grafo(("Vieja mala", "negativa", "2026-12-10"), ("Nueva buena", "positiva", "2026-12-18")))
    t = tendencia(db, acc)
    assert t["estado"] == "FAVORABLE" and t["ultima"]["titulo"] == "Nueva buena"
    assert tendencia(db, acc, "PAMP")["estado"] == "SIN_INFORMACION"


@pytest.mark.parametrize(("noticias", "estado"), [
    ([("a", "positiva", "2026-12-18"), ("b", "negativa", "2026-12-18")], "CONTRADICTORIA"),
    ([("a", "incierta", "2026-12-18")], "INCIERTA"),
    ([("a", "positiva", "2025-10-01")], "SIN_NOVEDADES"),
    ([("a", "positiva", "2026-12-01", {"validTo": "2026-12-05"})], "SIN_NOVEDADES"),
    ([("a", "positiva", "2026-12-22")], "SIN_NOVEDADES"),  # publicada después del corte
])
def test_estados(db, acc, noticias, estado):  # noqa: F811
    guardar(db, acc, grafo(*noticias))
    assert tendencia(db, acc)["estado"] == estado


def test_analiza_una_sola_vez_por_version_y_no_mira_el_futuro(db, acc, monkeypatch):  # noqa: F811
    hechas, original = [], tn.analizar
    monkeypatch.setattr(tn, "analizar", lambda d, s: (hechas.append(s), original(d, s))[1])
    guardar(db, acc, grafo(("Buena", "positiva", "2026-12-18")))
    guardar(db, acc, grafo(("Mala", "negativa", "2026-12-21")), version=2, antes=-60_000)  # llega un minuto después
    for _ in range(5):
        assert tendencia(db, acc)["estado"] == "FAVORABLE"
    assert hechas == ["EDN"]
    assert tendencia(db, acc, corte=hora(len(ABCD)))["estado"] == "DESFAVORABLE" and len(hechas) == 2


def test_banco_galicia_es_ggal(db, acc):  # noqa: F811
    guardar(db, acc, grafo(("Balance", "positiva", "2026-12-18"), empresa="Banco Galicia"))
    assert tendencia(db, acc, "GGAL")["estado"] == "FAVORABLE"


def test_la_base_de_comparacion_lee_el_grafo_de_broker(db, acc):  # noqa: F811
    guardar(db, acc, grafo(("Buena", "positiva", "2026-12-18")))
    with tn.leer_de(db, acc):
        assert tendencia(db, "otra-cuenta")["estado"] == "FAVORABLE"
    assert tendencia(db, "otra-cuenta")["estado"] == "SIN_INFORMACION"


# --- la decisión

def decidir(db, acc, estrategia=AZIZ, mode="real", run_id=None):  # noqa: F811
    d = datos(ABCD, volumen=[200] * len(ABCD), anual=[9600 + 100 * (i % 2) for i in range(60)])
    with db.begin() as c:
        from backend import settings
        settings_ok = {**CONFIG, "nivel3.ganancia_minima_operacion": 0}
        for k in ("nivel2.interprete", "nivel3.proponente"):
            c.execute(settings.table.insert().prefix_with("OR REPLACE").values(key=k, value="mecanico", updated_at=0, updated_by=acc))
        return autorizador.autorizar(c, acc, intencion="COMPRA", instrumento={"simbolo": "EDN", "moneda": "ARS"}, corte=CORTE, datos=d,
                               cartera={"saldo_disponible": 10_000_000, "lotes": [], "mercado_abierto": True}, estrategia=estrategia,
                               config=settings_ok, day=DIA, mode=mode, run_id=run_id)


def test_aziz_no_compra_sin_noticia_y_lo_dice(db, acc):  # noqa: F811
    r = decidir(db, acc)
    assert r["accion"] == "ESPERAR" and "falta la noticia" in r["motivo"] and "no tiene noticias" in r["motivo"]


def test_aziz_compra_con_noticia_de_la_rueda_anterior_buena_o_mala(db, acc):  # noqa: F811
    guardar(db, acc, grafo(("Balance flojo", "negativa", "2026-12-20", {"fuente": {"linkCheck": "sin_comprobar"}})))
    r = decidir(db, acc)
    assert r["accion"] == "COMPRAR" and "«Balance flojo» (enlace sin comprobar)" in r["motivo"]
    visto = panel_simulado.resumen_decisiones([r])[0]["tendencia"]
    assert visto == {"estado": "DESFAVORABLE", "titulo": "Balance flojo", "fecha": "2026-12-20", "sin_comprobar": True}


@pytest.mark.parametrize(("noticia", "dice"), [
    (("Vieja", "positiva", "2026-12-10"), "es del 10/12"),
    (("Rumor", "positiva", "2026-12-21", {"confirmation": "rumor"}), "rumores"),
])
def test_aziz_no_compra_con_una_noticia_vieja_ni_con_un_rumor(db, acc, noticia, dice):  # noqa: F811
    guardar(db, acc, grafo(noticia))
    r = decidir(db, acc)
    assert r["accion"] == "ESPERAR" and dice in r["motivo"]


def test_con_precios_inventados_no_se_exige_y_en_un_dia_real_grabado_si(db, acc):  # noqa: F811
    assert "Con precios inventados" in decidir(db, acc, mode="simulacion")["motivo"]
    with db.begin() as c:
        c.execute(sim_runs.insert().values(id="r", account_id=acc, real_anchor=0, virtual_anchor=0, replay=1))
    assert "falta la noticia" in decidir(db, acc, mode="simulacion", run_id="r")["motivo"]


def test_murphy_decide_igual_con_noticias_y_sin_ellas(db, acc):  # noqa: F811
    def sin_noticias(r):
        return {k: v for k, v in r.items() if k not in ("tendencia_noticias", "registro_id")} | {"proyeccion": {**r["proyeccion"], "registro_id": 0}}
    antes = decidir(db, acc, MURPHY)
    guardar(db, acc, grafo(("Quiebra", "negativa", DIA)))
    despues = decidir(db, acc, MURPHY)
    assert despues["tendencia_noticias"]["estado"] == "DESFAVORABLE" and sin_noticias(antes) == sin_noticias(despues)
