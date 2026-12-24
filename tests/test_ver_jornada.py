"""El reporte de la jornada (decisión 123): repetible, fiel al corte de Broker y sin mirar el futuro al decidir."""

import json
import re
from datetime import date

import pytest

from scripts.ver_jornada import que_paso, reporte, simular

DIA = date(2026, 10, 1)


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
        assert e["cortes"][0]["hora"] == "10:40" and e["cortes"][-1]["hora"] == "17:50"
        assert len(e["cortes"]) == 44
        assert all(c["precio"] == e["precios"][c["i"]] for c in e["cortes"])


def test_cortes_mas_seguidos_sobre_la_misma_curva():
    base, dos = simular(DIA), simular(DIA, cada=2)
    for a, b in zip(base["empresas"], dos["empresas"], strict=True):
        assert a["precios"] == b["precios"] and len(b["cortes"]) == 5 * (len(a["cortes"]) - 1) + 5
        assert {c["hora"] for c in a["cortes"]} <= {c["hora"] for c in b["cortes"]}
        assert all(c["precio"] == b["precios"][c["i"]] for c in b["cortes"])


def test_las_cuentas_coinciden_con_el_motivo_de_la_decision(datos):
    """Las cuentas se recalculan para el reporte: tienen que ser las mismas que usó el nivel 3 al decidir."""
    vistos = 0
    for c in (c for e in datos["empresas"] for c in e["cortes"]):
        m = re.match(r"Ganaría \$ ([\d.,]+) y arriesgaría \$ ([\d.,]+)", c["motivo"])
        if m:
            ganaria, arriesgaria = (int(re.sub(r"[.,]", "", x)) for x in m.groups())
            assert (c["cuentas"]["beneficio"], c["cuentas"]["riesgo"]) == (ganaria, arriesgaria)
            vistos += 1
    assert vistos > 50 or "Murphy" not in datos["estrategia"]  # Roberto IA no compara ganancia y riesgo (decisión 190)


def _sin_propuestas(cargar):
    """La estrategia sin las propuestas 192 y 193: con ellas Murphy casi no opera y no habría órdenes para revisar en el reporte."""
    def cargada(*args, **kwargs):
        estrategia = cargar(*args, **kwargs)
        for t in estrategia["nivel_1"]["tecnicas"]:
            for clave in ("un_toque", "cambio_de_rol"):
                t["parametros"].pop(clave, None)
        estrategia["configuracion"]["parametros"].pop("salida_dentro_de_la_rueda", None)
        return estrategia
    return cargada


def test_las_ordenes_dicen_cuando_se_pusieron_y_como_terminaron(monkeypatch):
    """9/10: Murphy pone compras y ventas programadas; unas se ejecutan, otras se cancelan y una cambia de precio."""
    import backend.api  # noqa: F401  (carga los módulos en el orden de la aplicación)
    from backend import strategies

    for nombre in ("active", "load"):
        monkeypatch.setattr(strategies, nombre, _sin_propuestas(getattr(strategies, nombre)))
    e = next(e for e in simular(date(2026, 10, 9))["empresas"] if e["simbolo"] == "AAPL")
    ordenes = e["ordenes"]
    assert {o["lado"] for o in ordenes} == {"Compra", "Venta"}
    horas = {c["hora"] for c in e["cortes"]}
    for o in ordenes:
        assert o["hora"] in horas and o["fin"] > o["hora"]
        assert (o["estado"] == "EJECUTADA") == bool(o["ejecuciones"])
        for f in o["ejecuciones"]:  # se ejecuta a su precio, cuando la curva lo toca
            real = e["precios"][f["i"]]
            assert f["precio"] == o["precio"] and (real <= o["precio"] if o["lado"] == "Compra" else real >= o["precio"])
    for o in (o for o in ordenes if o["reemplaza"]):
        anterior = next(a for a in ordenes if (a["lado"], a["lote"], a["hora"]) == (o["lado"], o["lote"], o["reemplaza"]))
        assert anterior["cambiada"] and anterior["fin"] == o["hora"]
    assert any(o["reemplaza"] for o in ordenes)


def test_el_reporte_lleva_los_datos_y_no_se_puede_cortar_el_script(datos):
    html = reporte({**datos, "fecha": "</script>"})
    crudo = re.search(r'id="datos">(.*?)</script>', html, re.DOTALL).group(1)
    assert json.loads(crudo)["fecha"] == "</script>" and "__DATOS__" not in html
