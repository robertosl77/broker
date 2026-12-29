"""Parámetros editables desde la aplicación: valores iniciales, validación y permisos."""

import pytest
from test_news_cycle import setup as news_setup  # noqa: F401


@pytest.fixture
def setup(news_setup):  # noqa: F811
    return news_setup


def by_key(body):
    return {i["key"]: i for i in body["items"]}


def test_los_valores_iniciales_son_los_acordados_y_lo_no_definido_queda_vacio(setup):
    db, account, provider, api = setup
    items = by_key(api.get("/api/settings").json())
    assert items["nivel3.cantidad_maxima_compra"]["value"] == 1
    assert "nivel3.horizonte_intradia" not in items  # decisión 167: el plazo se elige con la estrategia
    assert "nivel3.delta_minimo_neto" not in items  # el delta es de la estrategia (I-034), no un parámetro global
    assert items["nivel3.comision_compra_pct"]["value"] == 0.6655  # ESTIMADO con la tabla pública de IOL
    assert items["simulador.participacion_volumen_pct"]["value"] == 10
    assert items["nivel4.frecuencia_datos_iol"]["value"] == "online"
    assert items["nivel4.frecuencia_datos_iol"]["type"] == "choice:online|1|5|10"


def test_solo_el_administrador_cambia_y_se_validan_los_tipos(setup, monkeypatch):
    db, account, provider, api = setup
    monkeypatch.setenv("BROKER_AI_ADMIN_EMAILS", "nobody@example.test")
    # decisión 78: un usuario común no cambia (ni ve) parámetros del sistema, pero sí sus preferencias
    assert api.post("/api/settings", json={"key": "nivel3.comision_compra_pct", "value": 1}).status_code == 403
    assert api.post("/api/settings", json={"key": "ollama.modelo", "value": "x"}).status_code == 403
    visto = by_key(api.get("/api/settings").json())
    assert "ollama.url" not in visto and "nivel3.comision_compra_pct" not in visto
    assert set(visto) == {"nivel3.cantidad_maxima_compra", "nivel3.ganancia_minima_operacion", "nivel3.delta_perdida_diaria_empresa", "simulador.capital_inicial",
                          "noticias.si_faltan", "grafico.ocultos"}
    # decisión 116: lo oculto del gráfico lo guarda cada usuario común
    assert api.post("/api/settings", json={"key": "grafico.ocultos", "value": ["medias"]}).status_code == 200
    assert by_key(api.get("/api/settings").json())["grafico.ocultos"]["value"] == ["medias"]
    # la proyección también se apaga desde la leyenda: si no se admite, no se recuerda ni eso ni lo que se apague después
    assert api.post("/api/settings", json={"key": "grafico.ocultos", "value": ["medias", "proyeccion", "ganancias"]}).status_code == 200
    propio = api.post("/api/settings", json={"key": "nivel3.cantidad_maxima_compra", "value": 3}).json()
    assert by_key(propio)["nivel3.cantidad_maxima_compra"]["value"] == 3
    with db.connect() as c:
        from backend import settings as st
        assert st.values(c, account)["nivel3.cantidad_maxima_compra"] == 3
        assert st.values(c)["nivel3.cantidad_maxima_compra"] == 1  # no cambia la de los demás
    monkeypatch.setenv("BROKER_AI_ADMIN_EMAILS", "approved@example.test")
    assert api.post("/api/settings", json={"key": "nada", "value": 1}).status_code == 404
    assert api.post("/api/settings", json={"key": "nivel3.cantidad_maxima_compra", "value": -5}).status_code == 400
    assert api.post("/api/settings", json={"key": "nivel3.comision_compra_pct", "value": 120}).status_code == 400
    assert api.post("/api/settings", json={"key": "nivel3.horizonte_intradia", "value": False}).status_code == 404
    body = api.post("/api/settings", json={"key": "nivel3.cantidad_maxima_compra", "value": 2}).json()
    assert by_key(body)["nivel3.cantidad_maxima_compra"]["value"] == 2
    body = api.post("/api/settings", json={"key": "nivel3.comision_compra_pct", "value": None}).json()
    assert by_key(body)["nivel3.comision_compra_pct"]["value"] is None


def test_las_opciones_de_noticias_viven_en_parametros(setup, monkeypatch):
    """Decisión 81: frecuencia del incremental (dueño) y qué hacer si faltan noticias (cada usuario)."""
    db, account, provider, api = setup
    monkeypatch.setenv("BROKER_AI_ADMIN_EMAILS", "approved@example.test")
    from backend import news
    assert api.post("/api/settings", json={"key": "noticias.frecuencia_incremental_min", "value": 2}).status_code == 400
    assert api.post("/api/settings", json={"key": "noticias.frecuencia_incremental_min", "value": 30}).status_code == 200
    with db.connect() as c:
        assert news.incremental_minutes(c) == 30
    assert api.post("/api/settings", json={"key": "noticias.si_faltan", "value": "nunca"}).status_code == 400
    assert api.post("/api/settings", json={"key": "noticias.si_faltan", "value": "operar"}).status_code == 200
    with db.connect() as c:
        assert news.politica(c, account) == "operar"


def test_valor_guardado_deja_de_ser_estimado(setup):
    """Decisión 103: guardar (aunque sea el mismo valor) confirma el parámetro."""
    db, account, provider, api = setup
    items = {i["key"]: i for i in api.get("/api/settings").json()["items"]}
    assert items["nivel3.comision_compra_pct"]["confirmed"] is False
    items = {i["key"]: i for i in api.post("/api/settings", json={"key": "nivel3.comision_compra_pct",
                                                                  "value": 0.6655}).json()["items"]}
    assert items["nivel3.comision_compra_pct"]["confirmed"] is True


def test_el_motor_de_prueba_ya_no_es_una_opcion(setup, monkeypatch):
    """Decisión 139: quien lo tenía guardado pasa al mecánico."""
    from conftest import DE_FABRICA

    from backend import settings, store
    db, account, provider, api = setup
    monkeypatch.setattr(settings, "DEFINITIONS", [DE_FABRICA.get(d[0], d) for d in settings.DEFINITIONS])
    with db.begin() as c:
        c.execute(store.settings.insert().values(key="nivel2.interprete", value="prueba", updated_at=0, updated_by=account))
        assert {settings.get(c, k) for k in DE_FABRICA} == {"mecanico"}
    assert all("prueba" not in d[2] + d[3] + d[5] for d in DE_FABRICA.values())


def test_delta_diario_reemplaza_booleano_y_migra_la_preferencia(setup):
    from backend import settings as st
    from backend.store import account_settings
    db, account, provider, api = setup
    key = "nivel3.delta_perdida_diaria_empresa"
    items = by_key(api.get("/api/settings").json())
    assert key in items and items[key]["value"] == 0
    assert "nivel3.permitir_perdida" not in items
    assert api.post("/api/settings", json={"key": key, "value": -1}).status_code == 400
    with db.begin() as c:
        c.execute(account_settings.insert().values(account_id=account, key="nivel3.permitir_perdida", value=True, updated_at=0))
    with db.connect() as c:
        assert st.values(c, account)[key] is None
    with db.begin() as c:
        c.execute(account_settings.update().where(account_settings.c.account_id == account,
                                                  account_settings.c.key == "nivel3.permitir_perdida").values(value=False))
    with db.connect() as c:
        assert st.values(c, account)[key] == 0
    respuesta = api.post("/api/settings", json={"key": key, "value": 10000})
    assert respuesta.status_code == 200
    assert by_key(respuesta.json())[key]["value"] == 10000
