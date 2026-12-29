"""Noticias gratis (decisión 255): horarios, línea de tiempo, clave, grafo y que no influyan en compras ni ventas."""

from datetime import UTC, datetime, timedelta

import pytest
import requests
import sqlalchemy as sa
from test_broker import api, db, login  # noqa: F401
from test_iol import base  # noqa: F401

from backend import listas, news, news_feeds, news_free
from backend.nivel3 import tendencia_noticias
from backend.simulation import ZONE
from backend.store import free_news_keys, free_news_notes, news_graph_versions

CLAVE = "secreta-" + "x" * 24


def a_las(hora, dia=29):  # 29/12/2026: martes
    return datetime(2026, 12, dia, *map(int, hora.split(":")), tzinfo=ZONE)


class Red:
    """Contesta por cada sitio; `cae` son los que no responden."""

    def __init__(self):
        self.cae, self.pedidos = {}, []

    def __call__(self, url, params=None, **_):
        sitio = next(s for s in ("gnews", "yahoo", "ambito") if s in url)
        self.pedidos.append((sitio, params))
        if sitio in self.cae:
            if isinstance(self.cae[sitio], Exception):
                raise self.cae[sitio]
            return self.respuesta({}, self.cae[sitio])
        if sitio == "gnews":
            return self.respuesta({"articles": [{"title": "YPF anunció una inversión", "url": "https://n.test/ypf", "description": "", "source": {"name": "Diario"},
                                                 "publishedAt": "2026-12-28T12:00:00Z"}] if "YPF" in params["q"] else []})
        if sitio == "yahoo":
            return self.respuesta({"news": [
                {"title": "Apple sues a supplier", "link": "https://n.test/aapl", "publisher": "Wire", "providerPublishTime": 1798480000, "relatedTickers": ["AAPL"]},
                {"title": "Otra cosa", "link": "https://n.test/otra", "publisher": "Wire", "providerPublishTime": 1798480000, "relatedTickers": ["AAPL"]},
            ] if params["q"] == "AAPL" else []})
        r = self.respuesta(None)
        r._content = ("<rss><channel><item><title>YPF sube</title><link>https://n.test/ambito</link><description>&lt;b&gt;Energía&lt;/b&gt;</description>"
                      "<pubDate>Tue, 29 Dec 2026 11:00:00 GMT</pubDate></item></channel></rss>").encode()
        return r

    @staticmethod
    def respuesta(datos, codigo=200):
        r = requests.Response()
        r.status_code, r.headers["Content-Type"], r.json = codigo, "application/json", lambda: datos
        r._content = b""
        return r


@pytest.fixture
def red(monkeypatch):
    r = Red()
    monkeypatch.setattr(news_feeds.requests, "get", r)
    monkeypatch.setattr(listas, "leer", lambda c, account, modo: [
        {"symbol": "YPFD", "name": "YPF S.A.", "kind": "Acción"}, {"symbol": "AAPL", "name": "Cedear Apple Inc.", "kind": "CEDEAR"}])
    monkeypatch.setattr(news, "MARKET_CALENDAR", None)
    return r


@pytest.fixture
def clave(monkeypatch, tmp_path, base, red):  # noqa: F811
    from cryptography.fernet import Fernet
    monkeypatch.setenv("BROKER_SECRETS_KEY", Fernet.generate_key().decode())
    with base.begin() as c:
        c.execute(free_news_keys.insert().values(source="gnews", name="Gratis", secret=news.cipher().encrypt(CLAVE.encode()).decode(), updated_at=0))


def correr(base, fuente, hora, dia=29):  # noqa: F811
    return news_free.correr(base, fuente, a_las(hora, dia), dormir=lambda _: None)


def paso(base, fuente, hora, dia=29):  # noqa: F811
    with base.connect() as c:
        return news_free.paso(c, fuente, a_las(hora, dia))


def test_cada_fuente_en_su_horario_y_despues_lo_nuevo_cada_hora(base, clave):  # noqa: F811
    hechas = {f: [] for f in news_free.FUENTES}
    t = a_las("08:00")
    while t < a_las("20:00"):
        for f, horas in hechas.items():
            if news_free.correr(base, f, t, dormir=lambda _: None):
                horas.append(f"{t:%H:%M}")
        t += timedelta(minutes=5)
    cada_hora = ["11:30", "12:30", "13:30", "14:30", "15:30", "16:30"]
    assert hechas == {"gnews": ["09:00"], "ambito": ["09:30", *cada_hora], "yahoo": ["10:00", *cada_hora]}
    with base.connect() as c:
        assert c.scalar(sa.select(sa.func.count()).select_from(free_news_notes)) == 3  # lo repetido no se suma otra vez
    assert paso(base, "ambito", "20:00")["detail"].startswith("Conectó bien: ninguna nueva. Hoy: 09:30, 1 nueva; 11:30, ninguna nueva; 12:30,")


def test_abierto_tarde_hace_la_que_falto_y_nada_despues_de_las_17_ni_el_fin_de_semana(base, clave):  # noqa: F811
    assert correr(base, "gnews", "14:10") == "ok" and correr(base, "yahoo", "14:10") == "ok"
    assert correr(base, "yahoo", "14:20") is None
    assert correr(base, "ambito", "17:00") is None and correr(base, "ambito", "12:00", dia=26) is None
    assert "estuvo apagado" in paso(base, "ambito", "17:00")["detail"] and paso(base, "ambito", "17:00")["status"] == "pending"


def test_si_falla_reintenta_en_ambar_y_termina_en_rojo(base, red):  # noqa: F811
    red.cae["ambito"] = requests.ConnectionError("https://x?apikey=" + CLAVE)
    assert correr(base, "ambito", "09:30") == "error" and correr(base, "ambito", "09:35") is None
    p = paso(base, "ambito", "09:35")
    assert p["status"] == "warning" and "Vuelve a probar" in p["detail"] and p["next"] == "11:30"
    correr(base, "ambito", "09:40"), correr(base, "ambito", "09:50")
    assert correr(base, "ambito", "10:30") is None and paso(base, "ambito", "10:30")["status"] == "error"
    with base.connect() as c:
        aviso, = news_free.alertas(c, a_las("10:30"))
        assert "Ámbito" in aviso["text"] and CLAVE not in aviso["text"]
    red.cae.clear()
    assert correr(base, "ambito", "11:30") == "ok" and paso(base, "ambito", "11:31")["status"] == "ok"
    assert "09:50, no se pudo; 11:30, 1 nueva." in paso(base, "ambito", "11:31")["detail"]


def test_la_que_quedo_cortada_no_bloquea(base, red, monkeypatch):  # noqa: F811
    def corta(*a, **k):
        raise KeyboardInterrupt
    monkeypatch.setattr(news_free, "buscar", corta)
    with pytest.raises(KeyboardInterrupt):
        correr(base, "ambito", "09:30")
    assert paso(base, "ambito", "09:31")["status"] == "running" and paso(base, "ambito", "09:41")["status"] == "warning"
    monkeypatch.undo()
    with base.connect() as c:
        assert news_free.pendiente(c, "ambito", a_las("09:41")) == 570


def test_sin_clave_gnews_queda_en_gris_y_las_otras_siguen(base, red):  # noqa: F811
    assert correr(base, "gnews", "09:00") is None and red.pedidos == []
    p = paso(base, "gnews", "09:05")
    assert p["status"] == "pending" and "Falta la clave" in p["detail"]
    assert correr(base, "yahoo", "10:00") == "ok"


def test_una_clave_nueva_vuelve_a_buscar_enseguida(base, clave, red):  # noqa: F811
    red.cae["gnews"] = 401
    for h in ("09:00", "09:10", "09:20"):
        correr(base, "gnews", h)
    assert len(red.pedidos) == 3 and correr(base, "gnews", "09:40") is None
    red.cae.clear()
    with base.begin() as c:
        c.execute(free_news_keys.update().values(updated_at=int(a_las("09:41").timestamp())))
    assert correr(base, "gnews", "09:42") == "ok" and paso(base, "gnews", "09:43")["status"] == "ok"


def test_solo_cuenta_la_nota_que_nombra_a_la_empresa():
    assert news_feeds.empresa("YPFD") == ("YPF", ("YPF",), True)
    assert news_feeds.empresa("BRKB", "Cedear Berkshire Hathaway Inc.", "CEDEAR") == ("BRKB", ("Berkshire Hathaway",), False)
    assert news_feeds.empresa("AGRO", "Agrometal S.A.", "Acción") == (None, ("Agrometal",), True)
    assert not news_feeds.nombra(("Transener",), "Transocean sube")
    assert news_feeds.nota("x", datetime.now(UTC), "", "javascript:alert(1)") is None


def base_del_grafo():
    return {"nodes": [{"id": "e", "label": "YPF S.A.", "kind": "empresa", "detail": "Petrolera", "sources": []},
                      {"id": "h", "label": "Hecho", "kind": "noticia", "detail": "d", "sources": [0]}],
            "edges": [], "impacts": [{"event": "h", "affected": "e", "direction": "positiva", "sources": [0]}], "corporateEvents": [], "evidence": [],
            "sources": [{"title": "s", "url": "https://n.test/s", "publishedAt": "2026-12-28"}], "generatedAt": 1, "model": "m", "provider": "GEMINI"}


def test_las_notas_entran_en_el_mismo_grafo_sin_interpretar(base, clave):  # noqa: F811
    viejo = base_del_grafo()
    with base.connect() as c:
        assert news_free.en_el_grafo(c, "acc1", viejo, a_las("12:00")) is viejo and news_free.en_el_grafo(c, "acc1", None, a_las("12:00")) is None
    correr(base, "gnews", "09:00"), correr(base, "yahoo", "10:00")
    with base.connect() as c:
        g = news_free.en_el_grafo(c, "acc1", viejo, a_las("12:00"))
        solo = news_free.en_el_grafo(c, "acc1", None, a_las("12:00"))
    ypf, = [n for n in g["nodes"] if n["kind"] == "empresa" and "YPF" in n["label"]]  # el nodo que ya estaba, no uno repetido
    nota, = [n for n in g["nodes"] if n["label"] == "YPF anunció una inversión"]
    assert {(e["from"], e["to"], e["label"]) for e in g["edges"]} >= {(nota["id"], ypf["id"], "menciona a")}
    assert nota["topic"] == "negocio" and "topic" not in ypf
    assert len(g["impacts"]) == 1 and g["model"] == "m" and ypf["detail"] == "Petrolera"
    assert g["sources"][nota["sources"][0]]["origin"] == "gratuita"
    assert {n["label"] for n in solo["nodes"]} >= {"YPF anunció una inversión", "Apple sues a supplier"} and viejo == base_del_grafo()


def test_no_influyen_en_compras_ni_ventas(base, clave):  # noqa: F811
    """Aziz acepta una noticia propia sin mirar si es buena o mala: si las notas llegaran a lo que leen los niveles, lo habilitarían a comprar."""
    corte = "2026-12-29 12:00"
    for f, h in (("gnews", "09:00"), ("ambito", "09:30"), ("yahoo", "10:00")):
        correr(base, f, h)
    with base.connect() as c:
        assert c.scalar(sa.select(sa.func.count()).select_from(free_news_notes)) == 3
        assert c.scalar(sa.select(sa.func.count()).select_from(news_graph_versions)) == 0
        t = tendencia_noticias.vigente(c, "acc1", "YPFD", corte)
        assert t["estado"] == "SIN_INFORMACION" and tendencia_noticias.reciente(t, None, corte) is None


def test_la_clave_se_guarda_cifrada_y_solo_la_maneja_el_dueno(api, db, red, monkeypatch):  # noqa: F811
    from cryptography.fernet import Fernet
    monkeypatch.setenv("BROKER_SECRETS_KEY", Fernet.generate_key().decode())
    monkeypatch.delenv("BROKER_AI_ADMIN_EMAILS", raising=False)
    nueva = {"name": "Mi GNews", "key": CLAVE}
    assert api.get("/api/news/free-key").status_code == 401
    login(api)
    assert api.post("/api/news/free-key", json=nueva).status_code == 403 and api.get("/api/news/free-key").status_code == 403
    assert api.post("/api/news/free-key/delete").status_code == 403
    monkeypatch.setattr(news, "is_admin", lambda c, account: True)
    red.cae["gnews"] = 401
    r = api.post("/api/news/free-key", json=nueva)
    assert r.status_code == 400 and "rechazó" in r.json()["detail"] and CLAVE not in r.text
    red.cae.clear()
    assert api.post("/api/news/free-key", json={"name": "Sin clave"}).status_code == 400
    assert api.post("/api/news/free-key", json=nueva).json() == {"notice": ""}
    assert api.post("/api/news/free-key", json={"name": "Otro nombre"}).status_code == 200  # el nombre se cambia sin volver a pegarla
    r = api.get("/api/news/free-key")
    assert r.json() == {"key": {"name": "Otro nombre", "ending": CLAVE[-4:]}} and CLAVE not in r.text
    with db.connect() as c:
        assert CLAVE not in c.scalar(sa.select(free_news_keys.c.secret)) and news_free.clave(c) == CLAVE
    assert api.post("/api/news/free-key/delete").status_code == 200 and api.get("/api/news/free-key").json() == {"key": None}


def test_la_linea_de_tiempo_de_real_muestra_las_tres_fuentes(api, red):  # noqa: F811
    login(api)
    pasos = api.get("/api/status").json()["realAgenda"]
    assert [p["label"] for p in pasos[:5]] == ["GNews", "Ámbito", "Yahoo", "Grafo de noticias", "Inicio de rueda"]
    assert [p["planned"] for p in pasos[:3]] == ["09:00", "09:30", "10:00"]


def grafo_de_hoy(base, hora, dia=29):  # noqa: F811
    with base.connect() as c:
        return news_free.linea(c, a_las(hora, dia), {"key": "news", "label": "Grafo de noticias", "status": "warning", "detail": "sin cuota.", "next": None})[-1]


def test_el_grafo_dice_si_hoy_se_armo(base, clave):  # noqa: F811
    assert grafo_de_hoy(base, "08:00")["status"] == "pending"
    correr(base, "gnews", "09:00")
    p = grafo_de_hoy(base, "09:05")
    assert p["status"] == "pending" and "ya buscó en GNews y falta Ámbito y Yahoo" in p["detail"]
    correr(base, "ambito", "09:30"), correr(base, "yahoo", "10:00")
    p = grafo_de_hoy(base, "10:01")
    assert (p["status"], p["actual"], p["next"]) == ("ok", "10:00", "11:30")
    assert p["detail"] == "Armado hoy con GNews, Ámbito y Yahoo: 3 nuevas. Búsqueda con IA: sin cuota."


def test_el_grafo_dice_si_hoy_no_se_armo_o_quedo_a_medias(base, red):  # noqa: F811
    assert "estuvo apagado" in grafo_de_hoy(base, "17:30")["detail"]
    red.cae |= {"ambito": requests.ConnectionError(), "yahoo": requests.ConnectionError()}
    correr(base, "ambito", "10:00"), correr(base, "yahoo", "10:00")
    p = grafo_de_hoy(base, "10:01")
    assert p["status"] == "warning" and "Hoy no se armó" in p["detail"] and "falta su clave" in p["detail"]
    assert grafo_de_hoy(base, "17:30")["status"] == "error"
    del red.cae["ambito"]
    correr(base, "ambito", "11:30")
    p = grafo_de_hoy(base, "11:31")
    assert p["status"] == "warning" and "Armado hoy solo con Ámbito: 1 nueva. No se pudo con Yahoo." in p["detail"]
    assert grafo_de_hoy(base, "12:00", dia=26)["detail"] == "sin cuota."  # sin rueda queda como estaba
