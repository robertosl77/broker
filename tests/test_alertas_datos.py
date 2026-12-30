"""Decisión 232: los problemas para obtener datos se ven en «Alertas» y se van solos."""

import pytest
import requests
from test_broker import api, db, login  # noqa: F401
from test_dia_real import AHORA
from test_historial import yahoo  # noqa: F401
from test_iol import base  # noqa: F401

from backend import alertas_datos, empresas_sim, historial, listas

REAL = {"connected": True, "phase": "running", "text": "Recibiendo precios de IOL."}
NOTICIAS = {"configured": True, "status": "ok", "detail": "", "research": {"flows": {"historical": {"failed": 0}, "incremental": {"failed": 0}}}}


def ver(c, modo="simulation", real=REAL, noticias=NOTICIAS):
    return alertas_datos.vigentes(c, "acc1", modo, real, noticias)


def test_yahoo_avisa_una_sola_vez_con_todas_las_empresas_y_se_va_solo(base, yahoo):  # noqa: F811
    empresas_sim.agregar(base, "acc1", "BMA")
    bien, yahoo["5m"] = yahoo["5m"], requests.ConnectionError()
    with base.connect() as c:
        siguen = [r["symbol"] for r in listas.leer(c, "acc1", "simulation")]
        assert ver(c) == []  # recién pedida: todavía no falló
    for s in siguen:
        historial.una(base, s, AHORA)
    with base.connect() as c:
        aviso, = ver(c)
        assert aviso["source"] == "Yahoo" and siguen[0] in aviso["text"] and f"y {len(siguen) - 3} más" in aviso["text"]
    yahoo["5m"] = bien
    for s in siguen:
        historial.una(base, s, AHORA)
    with base.connect() as c:
        assert ver(c) == []


def test_no_avisa_por_empresas_que_esa_cuenta_no_sigue(base, yahoo):  # noqa: F811
    yahoo["5m"] = requests.ConnectionError()
    historial.una(base, "ZZZZ", AHORA)
    with base.connect() as c:
        assert ver(c) == []


def test_iol_avisa_solo_en_real_y_solo_si_falla(base):  # noqa: F811
    falla = {"connected": True, "phase": "error", "text": "No se pudo llegar a IOL."}
    with base.connect() as c:
        assert ver(c, "real", falla) == [{"source": "IOL", "text": "No se pudo llegar a IOL."}]
        assert ver(c, "simulation", falla) == [] and ver(c, "real") == []


@pytest.mark.parametrize("cambio,avisa", [({"status": "warning", "detail": "Gemini sin cuota."}, True), ({"status": "warning", "configured": False}, False),
                                          ({"research": {"flows": {"historical": {"failed": 2}}}}, True), ({"status": "pending"}, False)])
def test_noticias_avisa_si_fallo_y_no_si_falta_configurar(base, cambio, avisa):  # noqa: F811
    with base.connect() as c:
        assert [x["source"] for x in ver(c, noticias=NOTICIAS | cambio)] == (["Noticias"] if avisa else [])


@pytest.mark.parametrize("n,texto", [(1, "A"), (2, "A y B"), (4, "A, B, C y D"), (5, "A, B, C y 2 más")])
def test_lista_de_empresas(n, texto):
    assert alertas_datos._lista(list("ABCDE"[:n])) == texto


def test_el_estado_lleva_los_avisos(api):  # noqa: F811
    login(api)
    assert api.get("/api/status").json()["dataAlerts"] == []
