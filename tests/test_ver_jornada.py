"""El reporte de la jornada (decisión 123): repetible, fiel al corte de Broker y sin mirar el futuro al decidir."""

import json
import re
from datetime import date

import pytest

from scripts.ver_jornada import que_paso, reporte, simular

DIA = date(2026, 12, 21)


@pytest.fixture(scope="module", params=["murphy", "roberto_ia"])
def datos(request):
    return simular(DIA, request.param)


def test_que_paso_compara_en_orden_compra_y_despues_venta():
    assert que_paso([102, 99, 101, 106], 100, 105, 95) == {
        "resultado": "CUMPLIDA", "compra_en": 1, "salida_en": 3, "toco_stop": False}
    # llegó a la venta antes de bajar a la compra: no sirve, no estaba comprado
    assert que_paso([106, 99, 101], 100, 105, 95)["resultado"] == "NO_LLEGO"
    assert que_paso([102, 103, 106], 100, 105, 95)["resultado"] == "NO_BAJO"
    assert que_paso([], 100, 105, 95)["resultado"] == "NO_BAJO"


def test_que_paso_avisa_si_toco_el_stop_antes_de_la_venta():
    assert que_paso([99, 94, 106], 100, 105, 95)["toco_stop"] is True
    assert que_paso([99, 106, 94], 100, 105, 95)["toco_stop"] is False


def test_la_misma_fecha_da_la_misma_jornada(datos):
    assert simular(DIA, "murphy" if "Murphy" in datos["estrategia"] else "roberto_ia") == datos


def test_un_corte_por_empresa_cada_diez_minutos(datos):
    assert [e["simbolo"] for e in datos["empresas"]] == ["EDN", "GGAL", "YPFD", "PAMP", "AAPL"]
    for e in datos["empresas"]:
        assert e["cortes"][0]["hora"] == "10:40" and e["cortes"][-1]["hora"] == "16:20"
        assert len(e["cortes"]) == 35
        assert all(c["precio"] == e["precios"][c["i"]] for c in e["cortes"])


def test_las_cuentas_coinciden_con_el_motivo_de_la_decision(datos):
    """Las cuentas se recalculan para el reporte: tienen que ser las mismas que usó el nivel 3 al decidir."""
    vistos = 0
    for c in (c for e in datos["empresas"] for c in e["cortes"]):
        m = re.match(r"Ganaría \$ ([\d.,]+) y arriesgaría \$ ([\d.,]+)", c["motivo"])
        if m:
            ganaria, arriesgaria = (int(re.sub(r"[.,]", "", x)) for x in m.groups())
            assert (c["cuentas"]["beneficio"], c["cuentas"]["riesgo"]) == (ganaria, arriesgaria)
            vistos += 1
    assert vistos > 50


def test_el_reporte_lleva_los_datos_y_no_se_puede_cortar_el_script(datos):
    html = reporte({**datos, "fecha": "</script>"})
    crudo = re.search(r'id="datos">(.*?)</script>', html, re.DOTALL).group(1)
    assert json.loads(crudo)["fecha"] == "</script>" and "__DATOS__" not in html
