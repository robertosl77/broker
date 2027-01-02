"""Noticias gratis (decisión 255): horarios, línea de tiempo, clave, grafo y que no influyan en compras ni ventas."""

from datetime import UTC, datetime, timedelta

import pytest
import requests
import sqlalchemy as sa
from test_broker import api, db, login  # noqa: F401
from test_iol import base  # noqa: F401

from backend import listas, news, news_feeds, news_free
from backend.nivel3 import tendencia_noticias
from backend.simulation import ZONE, virtual_now
from backend.store import (
    free_news_keys,
    free_news_notes,
    news_account_state,
    news_graph_versions,
)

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
    monkeypatch.setattr(listas, "leer", lambda c, account, modo, activas=True: [
        {"symbol": "YPFD", "name": "YPF S.A.", "kind": "Acción"}, {"symbol": "AAPL", "name": "Cedear Apple Inc.", "kind": "CEDEAR"}] if activas else [])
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
    t = a_las("07:00")
    while t < a_las("20:00"):
        for f, horas in hechas.items():
            if news_free.correr(base, f, t, dormir=lambda _: None):
                horas.append(f"{t:%H:%M}")
        t += timedelta(minutes=5)
    cada_hora = ["11:30", "12:30", "13:30", "14:30", "15:30", "16:30"]
    assert hechas == {"gnews": ["08:00"], "ambito": ["08:15", *cada_hora], "yahoo": ["08:30", *cada_hora]}
    with base.connect() as c:
        assert c.scalar(sa.select(sa.func.count()).select_from(free_news_notes)) == 3  # lo repetido no se suma otra vez
    assert paso(base, "ambito", "20:00")["detail"].startswith("Conectó bien: ninguna nueva. Hoy: 08:15, 1 nueva; 11:30,")


def test_abierto_tarde_hace_la_que_falto_y_nada_despues_de_las_17_ni_el_fin_de_semana(base, clave):  # noqa: F811
    assert correr(base, "gnews", "14:10") == "ok" and correr(base, "yahoo", "14:10") == "ok"
    assert correr(base, "yahoo", "14:20") is None
    assert correr(base, "ambito", "17:00") is None and correr(base, "ambito", "12:00", dia=26) is None
    assert "estuvo apagado" in paso(base, "ambito", "17:00")["detail"] and paso(base, "ambito", "17:00")["status"] == "pending"


def test_si_falla_reintenta_en_ambar_y_termina_en_rojo(base, red):  # noqa: F811
    red.cae["ambito"] = requests.ConnectionError("https://x?apikey=" + CLAVE)
    assert correr(base, "ambito", "08:15") == "error" and correr(base, "ambito", "08:20") is None
    p = paso(base, "ambito", "08:20")
    assert p["status"] == "warning" and "Vuelve a probar" in p["detail"] and p["next"] == "10:15"
    correr(base, "ambito", "08:25"), correr(base, "ambito", "08:35")
    assert correr(base, "ambito", "09:30") is None and paso(base, "ambito", "09:30")["status"] == "error"
    with base.connect() as c:
        aviso, = news_free.alertas(c, a_las("09:30"))
        assert "Ámbito" in aviso["text"] and CLAVE not in aviso["text"]
    red.cae.clear()
    assert correr(base, "ambito", "11:30") == "ok" and paso(base, "ambito", "11:31")["status"] == "ok"
    assert "08:35, no se pudo; 11:30, 1 nueva." in paso(base, "ambito", "11:31")["detail"]


def test_la_que_quedo_cortada_no_bloquea(base, red, monkeypatch):  # noqa: F811
    def corta(*a, **k):
        raise KeyboardInterrupt
    monkeypatch.setattr(news_free, "buscar", corta)
    with pytest.raises(KeyboardInterrupt):
        correr(base, "ambito", "08:15")
    assert paso(base, "ambito", "08:16")["status"] == "running" and paso(base, "ambito", "08:26")["status"] == "warning"
    monkeypatch.undo()
    with base.connect() as c:
        assert news_free.pendiente(c, "ambito", a_las("08:26")) == 495


def test_sin_clave_gnews_queda_en_gris_y_las_otras_siguen(base, red):  # noqa: F811
    assert correr(base, "gnews", "08:00") is None and red.pedidos == []
    p = paso(base, "gnews", "08:05")
    assert p["status"] == "pending" and "Falta la clave" in p["detail"]
    assert correr(base, "yahoo", "08:30") == "ok"


def test_una_clave_nueva_vuelve_a_buscar_enseguida(base, clave, red):  # noqa: F811
    red.cae["gnews"] = 401
    for h in ("08:00", "08:10", "08:20"):
        correr(base, "gnews", h)
    assert len(red.pedidos) == 1 and correr(base, "gnews", "08:25") is None
    red.cae.clear()
    with base.begin() as c:
        c.execute(free_news_keys.update().values(updated_at=int(a_las("08:26").timestamp())))
    assert correr(base, "gnews", "08:27") == "ok" and paso(base, "gnews", "08:28")["status"] == "ok"


def test_solo_cuenta_la_nota_que_nombra_a_la_empresa():
    assert news_feeds.empresa("YPFD") == ("YPF", ("YPF",), True)
    assert news_feeds.empresa("BRKB", "Cedear Berkshire Hathaway Inc.", "CEDEAR") == ("BRKB", ("Berkshire Hathaway",), False)
    assert news_feeds.empresa("AGRO", "Agrometal S.A.", "Acción") == (None, ("Agrometal",), True)
    assert not news_feeds.nombra(("Transener",), "Transocean sube")
    assert news_feeds.nombra(("Coca-Cola",), "Coca Cola sube") and news_feeds.nombra(("Mercado Libre",), "MERCADO-LIBRE sube")
    assert news_feeds.nombra(news_feeds.empresa("FCX")[1], "Freeport McMoRan (FCX) Stock") and news_feeds.nombra(news_feeds.empresa("QCOM")[1], "NXPI vs QCOM")
    assert news_feeds.nota("x", datetime.now(UTC), "", "javascript:alert(1)") is None


def base_del_grafo():
    return {"nodes": [{"id": "e", "label": "YPF S.A.", "kind": "empresa", "detail": "Petrolera", "sources": []},
                      {"id": "h", "label": "Hecho", "kind": "noticia", "detail": "d", "sources": [0]}],
            "edges": [], "impacts": [{"event": "h", "affected": "e", "direction": "positiva", "sources": [0]}], "corporateEvents": [], "evidence": [],
            "sources": [{"title": "s", "url": "https://n.test/s", "publishedAt": "2026-12-28"}], "generatedAt": 1, "model": "m", "provider": "GEMINI"}


def test_las_notas_entran_en_el_mismo_grafo_sin_interpretar(base, clave):  # noqa: F811
    viejo = base_del_grafo()
    with base.connect() as c:
        assert len(news_free.en_el_grafo(c, "acc1", viejo, a_las("12:00"))["nodes"]) == len(viejo["nodes"]) and news_free.en_el_grafo(c, "acc1", None, a_las("12:00")) is None
    # La consolidación por identidad del emisor necesita el perfil contrastado.
    from test_company_graphs import _saved
    with base.begin() as c:
        _saved(c, "YPFD", int(a_las("08:00").timestamp()), {
            "entity": "cik:0000904851", "identityVerified": True,
            "aliases": ["YPF", "YPF S.A."],
            "nodes": [{"id":"cik:0000904851","label":"YPF S.A.","kind":"empresa"}],
        })
    correr(base, "gnews", "08:00"), correr(base, "yahoo", "08:30")
    with base.connect() as c:
        g = news_free.en_el_grafo(c, "acc1", viejo, a_las("12:00"))
        solo = news_free.en_el_grafo(c, "acc1", None, a_las("12:00"))
    ypf, = [n for n in g["nodes"] if n["kind"] == "empresa" and "YPF" in n["label"]]  # el nodo que ya estaba, no uno repetido
    nota, = [n for n in g["nodes"] if n["label"] == "YPF anunció una inversión"]
    assert {(e["from"], e["to"], e["label"]) for e in g["edges"]} >= {(nota["id"], ypf["id"], "menciona a")}
    assert nota["topic"] == "negocio" and "topic" not in ypf
    assert len(g["impacts"]) == 1 and g["legacyModel"] == "m" and g["model"] == "Fuentes gratuitas + evidencia previa" and ypf["detail"] == "Petrolera"
    assert g["sources"][nota["sources"][0]]["origin"] == "gratuita"
    assert {n["label"] for n in solo["nodes"]} >= {"YPF anunció una inversión", "Apple sues a supplier"} and viejo == base_del_grafo()


def test_no_influyen_en_compras_ni_ventas(base, clave):  # noqa: F811
    """Aziz acepta una noticia propia sin mirar si es buena o mala: si las notas llegaran a lo que leen los niveles, lo habilitarían a comprar."""
    corte = "2026-12-29 12:00"
    for f, h in (("gnews", "08:00"), ("ambito", "08:15"), ("yahoo", "08:30")):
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
    assert [p["label"] for p in pasos[:6]] == ["GNews", "Ámbito", "Yahoo", "Grafo de noticias", "Grafos de empresas", "Inicio de rueda"]
    assert [p["planned"] for p in pasos[:3]] == ["08:00", "08:15", "08:30"]


def grafo_de_hoy(base, hora, dia=29):  # noqa: F811
    with base.connect() as c:
        return news_free.linea(c, a_las(hora, dia), {"key": "news", "label": "Grafo de noticias", "status": "warning", "detail": "sin cuota.", "next": None})[-1]


def test_el_grafo_dice_si_hoy_se_armo(base, clave):  # noqa: F811
    assert grafo_de_hoy(base, "07:00")["status"] == "pending"
    correr(base, "gnews", "08:00")
    p = grafo_de_hoy(base, "08:05")
    assert p["status"] == "pending" and "ya buscó en GNews y falta Ámbito y Yahoo" in p["detail"]
    correr(base, "ambito", "08:15"), correr(base, "yahoo", "08:30")
    p = grafo_de_hoy(base, "08:31")
    assert (p["status"], p["actual"], p["next"]) == ("ok", "08:30", "11:30")
    assert p["detail"] == "Armado hoy con GNews, Ámbito y Yahoo: 3 nuevas."


def test_el_grafo_dice_si_hoy_no_se_armo_o_quedo_a_medias(base, red):  # noqa: F811
    assert "estuvo apagado" in grafo_de_hoy(base, "17:30")["detail"]
    red.cae |= {"ambito": requests.ConnectionError(), "yahoo": requests.ConnectionError()}
    correr(base, "ambito", "08:30"), correr(base, "yahoo", "08:30")
    p = grafo_de_hoy(base, "08:31")
    assert p["status"] == "warning" and "Hoy no se armó" in p["detail"] and "falta su clave" in p["detail"]
    assert grafo_de_hoy(base, "17:30")["status"] == "error"
    del red.cae["ambito"]
    correr(base, "ambito", "11:30")
    p = grafo_de_hoy(base, "11:31")
    assert p["status"] == "warning" and "Armado hoy solo con Ámbito: 1 nueva. No se pudo con Yahoo." in p["detail"]
    assert "Sin búsqueda automática hoy" in grafo_de_hoy(base, "12:00", dia=26)["detail"]


def test_la_calibracion_lleva_las_notas_del_dia_su_tema_y_las_busquedas(base, clave, red):  # noqa: F811
    correr(base, "gnews", "08:00")
    correr(base, "ambito", "08:15")
    red.cae["yahoo"] = 503
    correr(base, "yahoo", "08:30")
    red.cae.clear()
    correr(base, "yahoo", "11:30")
    with base.connect() as c:
        d, t = news_free.del_dia(c, "2026-12-29", ["YPFD", "AAPL"]), "\n".join(news_free.en_texto(c, "2026-12-29", ["YPFD", "AAPL"]))
        otra, ayer = "\n".join(news_free.en_texto(c, "2026-12-29", ["GGAL"])), news_free.del_dia(c, "2026-12-28", ["YPFD", "AAPL"])
    assert [(b["fuente"], b["hora"], b["estado"], b["nuevas"]) for b in d["busquedas"]] == [
        ("GNews", "08:00", "ok", 1), ("Ámbito", "08:15", "ok", 1), ("Yahoo", "08:30", "error", 0), ("Yahoo", "11:30", "ok", 1)]
    inversion = next(n for n in d["notas"] if n["fuente"] == "GNews")
    assert (inversion["empresas"], inversion["tema"], inversion["palabras"], inversion["decidio"]) == (["YPFD"], "negocio", "inversion", "titulo")
    assert "Inversiones, acuerdos y productos, por «inversion» | YPF anunció una inversión" in t and "Búsquedas de Yahoo: 08:30 FALLÓ (" in t
    sin = t[t.index("Sin clasificar ("):]
    assert "YPF sube" in sin and "Resumen: Energía" in sin and "YPF anunció" not in sin  # aparte, con lo que ayuda a ver qué se escapó
    assert "YPF" not in otra and "Con tema (0)" in otra and ayer == {"busquedas": [], "notas": []} and CLAVE not in t + str(d)


def test_la_copia_de_una_empresa_trae_aparte_las_de_su_rubro(base, clave):  # noqa: F811
    correr(base, "gnews", "08:00"), correr(base, "yahoo", "08:30")
    grafo = base_del_grafo()
    grafo["nodes"] += [{"id": "a", "label": "Apple", "kind": "empresa", "detail": "", "sources": []}, {"id": "s", "label": "Rubro de prueba", "kind": "sector", "detail": "", "sources": []}]
    dia = "2026-12-29"
    with base.connect() as c:
        assert news_free.rubros(c, "acc1", ["YPFD", "AAPL"]) == {}
        t = "\n".join(news_free.en_texto(c, dia, [], {}, sola="YPFD"))
        assert "no se sabe, el grafo no dice el rubro de YPFD" in t and "Apple" not in t
    grafo["edges"] = [{"from": "e", "to": "s", "label": "pertenece a", "sources": []}, {"from": "s", "to": "a", "label": "incluye a", "sources": []}]
    with base.begin() as c:
        c.execute(news_account_state.insert().values(account_id="acc1", status="ok", detail="", at=1, data=grafo))
    with base.connect() as c:
        r = news_free.rubros(c, "acc1", ["YPFD", "AAPL"])
        assert r == {"Rubro de prueba": ["YPFD", "AAPL"]}
        t = "\n".join(news_free.en_texto(c, dia, [], r, sola="YPFD"))
        propia, rubro = t.split("Del mismo rubro, según el grafo (Rubro de prueba; otras empresas seguidas: AAPL) (1):")
        assert "YPF anunció una inversión" in propia and "Apple sues" not in propia and "Apple sues" in rubro
        assert "Rubros según el grafo: Rubro de prueba: YPFD, AAPL." in "\n".join(news_free.en_texto(c, dia, ["YPFD", "AAPL"], r))


# --- Simulación (decisión 260) ---------------------------------------------------------------------------------------

@pytest.fixture(autouse=True)
def sin_cortes(monkeypatch):  # acá solo importa el reloj de la simulación
    monkeypatch.setattr("backend.simulation.store_cut", lambda *a, **k: None)


def simular(base, real, hora="10:30", dia=None, **k):  # noqa: F811
    from datetime import time

    from backend import simulation
    with base.begin() as c:
        news.select_mode(c, "acc1", "simulation")
        return simulation.start(c, "acc1", time.fromisoformat(hora), real, day=dia, **k)


def en_simulacion(base, real):  # noqa: F811
    """Una pasada del motor: qué hizo cada fuente."""
    return [news_free.correr(base, f, real, dormir=lambda _: None, account="acc1") for f in news_free.FUENTES]


def linea_simulada(base, real):  # noqa: F811
    with base.connect() as c:
        return news_free.linea(c, real, {"key": "news", "label": "Grafo de noticias", "status": "pending", "detail": "sin configurar.", "next": None},
                               news_free.simulada(c, "acc1", real))


def test_la_simulacion_arma_el_mismo_grafo_aunque_la_bolsa_real_este_cerrada(base, clave):  # noqa: F811
    noche = a_las("21:00")
    assert linea_simulada(base, noche)[0]["detail"] == "Se busca al iniciar la simulación."
    simular(base, noche)
    assert linea_simulada(base, noche)[-1]["status"] == "pending"
    assert en_simulacion(base, noche) == ["ok"] * 3 and en_simulacion(base, noche) == [None] * 3
    pasos = linea_simulada(base, noche)
    assert [p["status"] for p in pasos] == ["ok"] * 4 and pasos[-1]["actual"] == "10:30" and pasos[1]["next"] == "11:30"
    assert "Búsqueda real del 29/12 a las 21:00." in pasos[0]["detail"] and "se simula" not in pasos[0]["detail"]
    with base.connect() as c:
        assert c.scalar(sa.select(sa.func.count()).select_from(free_news_notes)) == 3
        assert c.scalar(sa.select(sa.func.count()).select_from(news_graph_versions)) == 0


def test_reiniciar_la_simulacion_usa_lo_que_ya_trajo(base, clave, red):  # noqa: F811
    simular(base, a_las("21:00"))
    en_simulacion(base, a_las("21:00"))
    hechos = len(red.pedidos)
    simular(base, a_las("21:05"))
    assert en_simulacion(base, a_las("21:05")) == ["reused"] * 3 and len(red.pedidos) == hechos
    assert linea_simulada(base, a_las("21:05"))[-1]["status"] == "ok"
    assert en_simulacion(base, a_las("22:06")) == [None, "ok", "ok"]  # pasó la hora simulada de las 11:30: lo nuevo, sin gastar GNews


def test_acelerada_busca_solo_el_primer_dia(base, clave, red, monkeypatch):  # noqa: F811
    monkeypatch.setattr("backend.simulation.VELOCIDADES", (1, 10, 900))
    monkeypatch.setattr(news_free, "reloj", lambda c, run, now: virtual_now(run, now))  # sin cortes, el otro la hace esperar
    real = a_las("20:00")
    simular(base, real, speed=10)
    t = real
    while t < real + timedelta(minutes=50):
        en_simulacion(base, t)
        t += timedelta(minutes=1)
    assert sum(s == "gnews" for s, _ in red.pedidos) == 1 and sum(s == "yahoo" for s, _ in red.pedidos) <= 4
    hechos = len(red.pedidos)
    simular(base, real, speed=10, dia=(real - timedelta(days=1)).date())
    tarde = real + timedelta(hours=1, minutes=30)
    with base.connect() as c:
        run, hora = news_free.simulada(c, "acc1", tarde)
        assert hora.date().isoformat() > run["first_day"]
    assert linea_simulada(base, tarde)[-1]["status"] == "pending"
    assert en_simulacion(base, tarde) == ["reused", "ok", "ok"]  # el primer día se fue sin buscar: lo hace una vez
    assert en_simulacion(base, tarde + timedelta(hours=2)) == [None] * 3 and len(red.pedidos) > hechos
    assert linea_simulada(base, tarde)[-1]["status"] == "ok"


def test_a_la_maxima_velocidad_igual_busca_una_vez(base, clave, red, monkeypatch):  # noqa: F811
    monkeypatch.setattr(news_free, "reloj", lambda c, run, now: virtual_now(run, now))
    simular(base, a_las("21:00"), speed=900)
    red.cae["yahoo"] = requests.ConnectionError()
    assert en_simulacion(base, a_las("21:01")) == ["ok", "ok", "error"]
    p = linea_simulada(base, a_las("21:02"))
    assert p[2]["status"] == "warning" and "Vuelve a probar" in p[2]["detail"] and p[-1]["status"] == "warning"
    en_simulacion(base, a_las("21:12")), en_simulacion(base, a_las("21:23"))
    assert en_simulacion(base, a_las("21:40")) == [None] * 3 and linea_simulada(base, a_las("21:40"))[2]["status"] == "error"


def test_un_dia_pasado_avisa_que_las_noticias_son_de_hoy(base, clave):  # noqa: F811
    simular(base, a_las("21:00"), dia=a_las("10:00", dia=9).date(), replay=True)
    assert en_simulacion(base, a_las("21:00")) == ["ok"] * 3
    for p in linea_simulada(base, a_las("21:00")):
        assert "hoy es 29/12), no del 09/12 que se simula" in p["detail"]


def test_la_busqueda_de_la_simulacion_no_reemplaza_la_de_real(base, clave, red):  # noqa: F811
    simular(base, a_las("07:00"), hora="11:30")
    assert en_simulacion(base, a_las("07:00")) == ["ok"] * 3
    assert correr(base, "ambito", "11:30") == "ok"
    simular(base, a_las("21:00"), paused=True)
    assert en_simulacion(base, a_las("21:00")) == [None] * 3
    with base.begin() as c:
        news.select_mode(c, "acc1", "real")
    simular_real = news_free.correr(base, "yahoo", a_las("21:00"), account="acc1")
    assert simular_real is None


def test_en_simulacion_una_falla_espera_y_se_ve(base, red):  # noqa: F811
    red.cae |= {"ambito": requests.ConnectionError(), "yahoo": requests.ConnectionError()}
    simular(base, a_las("21:00"))
    assert en_simulacion(base, a_las("21:00")) == [None, "error", "error"]
    simular(base, a_las("21:03"))
    assert en_simulacion(base, a_las("21:03")) == [None] * 3  # reiniciar no insiste antes de los 10 minutos
    red.cae.clear()
    assert en_simulacion(base, a_las("21:11")) == [None, "ok", "ok"]
    p = linea_simulada(base, a_las("21:11"))
    assert "falta su clave" in p[-1]["detail"] and p[-1]["status"] == "ok"


def test_el_panel_muestra_los_circulos_en_los_dos_modos(api, red):  # noqa: F811
    login(api)
    d = api.get("/api/status").json()
    for agenda in ("agenda", "realAgenda"):
        assert [p["label"] for p in d[agenda][:6]] == ["GNews", "Ámbito", "Yahoo", "Grafo de noticias", "Grafos de empresas", "Inicio de rueda"]
    assert d["news"]["otherDay"] == ""


# --- El reloj acelerado espera las búsquedas (decisión 263) ------------------------------------------------------------

ESPERA_REAL = news_free.espera


@pytest.fixture
def con_espera(monkeypatch):
    monkeypatch.setattr(news_free, "espera", ESPERA_REAL)


def reloj_de(base, real):  # noqa: F811
    """Una pasada del motor: deja el reloj donde corresponde, como `advance`."""
    from backend import simulation
    with base.begin() as c:
        run = simulation.active_run(c, "acc1")
        hora = simulation.reloj(c, run, real)
        if hora != virtual_now(run, real):
            simulation.fijar_reloj(c, run, real, hora)
        return f"{hora:%H:%M}"


@pytest.mark.parametrize("velocidad", [60, 300, 900])
def test_acelerada_busca_a_las_8_8_15_y_8_30(base, clave, con_espera, velocidad):  # noqa: F811
    t = a_las("21:00")
    simular(base, t, hora="07:00", dia=a_las("10:00", dia=14).date(), replay=True, speed=velocidad)
    lentas = {f: 10 for f in news_free.FUENTES}  # segundos que tarda el motor en llegar a cada una
    horas = []
    for _ in range(300):
        t += timedelta(seconds=1)
        horas.append(hora := reloj_de(base, t))
        for f in news_free.FUENTES:
            with base.connect() as c:
                toca = news_free.pendiente_simulado(c, f, t, news_free.simulada(c, "acc1", t))
            if toca:
                lentas[f] -= 1
                if not lentas[f]:
                    news_free.correr(base, f, t, dormir=lambda _: None, account="acc1")
        if hora >= "10:00":
            break
    assert {"08:00", "08:15", "08:30"} <= set(horas) and horas == sorted(horas) and horas[-1] >= "10:00"
    pasos = linea_simulada(base, t)
    assert [p["actual"] for p in pasos] == ["08:00", "08:15", "08:30", "08:30"] and {p["status"] for p in pasos} == {"ok"}


def test_el_reloj_no_espera_para_siempre_ni_sin_clave(base, red, con_espera):  # noqa: F811
    t = a_las("21:00")
    simular(base, t, hora="07:00", speed=900)
    horas = [reloj_de(base, t + timedelta(seconds=s)) for s in range(1, 150)]
    assert horas.count("08:00") == 1 and horas.count("08:15") <= news_free.ESPERA + 1 and horas[-1] > "10:30"
    p = linea_simulada(base, t)[0]
    assert p["note"] == "Falta la clave" and "Falta la clave de GNews" in p["detail"]
    red.cae["ambito"] = requests.ConnectionError()
    simular(base, t, hora="07:00", speed=900)
    assert reloj_de(base, t + timedelta(seconds=10)) == "08:15"
    assert news_free.correr(base, "ambito", t + timedelta(seconds=10), dormir=lambda _: None, account="acc1") == "error"
    assert reloj_de(base, t + timedelta(seconds=11)) == "08:30"  # la que falló no lo frena


def test_al_arrancar_se_descartan_las_busquedas_cortadas(base, red, monkeypatch):  # noqa: F811
    def corta(*a, **k):
        raise KeyboardInterrupt
    simular(base, a_las("21:00"))
    with monkeypatch.context() as m, pytest.raises(KeyboardInterrupt):
        m.setattr(news_free, "buscar", corta)
        en_simulacion(base, a_las("21:00"))
    assert en_simulacion(base, a_las("21:01"))[1] is None
    news_free.limpiar_cortadas(base)
    assert en_simulacion(base, a_las("21:01"))[1] in ("ok", "reused")


# --- Antes de la apertura, lo ya actualizado no se repite (decisión 311) -------------------------------------------------

def test_otra_simulacion_del_mismo_dia_no_repite_las_de_antes_de_abrir(base, clave, red):  # noqa: F811
    simular(base, a_las("12:00"))
    en_simulacion(base, a_las("12:00"))
    hechos = len(red.pedidos)
    for hora in ("15:00", "21:00"):  # pasaron más de 55 minutos
        simular(base, a_las(hora))
        assert en_simulacion(base, a_las(hora)) == ["reused"] * 3 and len(red.pedidos) == hechos
        assert {p["status"] for p in linea_simulada(base, a_las(hora))} == {"ok"}
    simular(base, a_las("21:30"), hora="11:30")  # dentro de la rueda sigue como estaba
    assert en_simulacion(base, a_las("21:30")) == ["reused", "ok", "ok"]
    simular(base, a_las("09:00", dia=30))  # otro día real
    assert en_simulacion(base, a_las("09:00", dia=30)) == ["ok"] * 3


def test_una_falla_no_cuenta_como_actualizada_ni_tapa_lo_que_ya_se_trajo(base, red):  # noqa: F811
    red.cae["ambito"] = requests.ConnectionError()
    simular(base, a_las("12:00"))
    assert en_simulacion(base, a_las("12:00")) == [None, "error", "ok"]
    red.cae.clear()
    simular(base, a_las("14:00"))
    assert en_simulacion(base, a_las("14:00")) == [None, "ok", "reused"]
    red.cae["ambito"] = requests.ConnectionError()
    simular(base, a_las("16:00"), hora="11:30")
    assert en_simulacion(base, a_las("16:00"))[1] == "error"
    simular(base, a_las("16:01"))
    assert en_simulacion(base, a_las("16:01"))[1] == "reused"


def test_en_real_la_de_la_manana_se_hace_una_vez(base, clave, red):  # noqa: F811
    simular(base, a_las("03:00"))
    assert en_simulacion(base, a_las("03:00")) == ["ok"] * 3
    assert correr(base, "ambito", "08:15") == "ok"  # la de madrugada no la reemplaza
    assert correr(base, "ambito", "10:15") is None and paso(base, "ambito", "10:16")["next"] == "11:30"
    assert correr(base, "ambito", "11:30") == "ok"
    red.cae["yahoo"] = requests.ConnectionError()
    assert correr(base, "yahoo", "08:30") == "error"
    red.cae.clear()
    assert paso(base, "yahoo", "10:00")["next"] == "10:15" and correr(base, "yahoo", "10:15") == "ok"
