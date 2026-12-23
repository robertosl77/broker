"""Ciclo de vida de los patrones de precio (decisión 163, #96). Cada caso sale de la auditoría de Murphy (M-P02)."""

import json
import shutil
import subprocess
from pathlib import Path
from random import Random

import pytest
from test_nivel1 import CORTE, INSTRUMENTO, PATRON, con_volumen, intradia, pedir, zigzag

from backend.nivel1 import ejecutor
from backend.nivel1.tecnicas import patrones_precio as pp
from backend.nivel2 import python as mecanico

DOBLE_TECHO = zigzag((4, 25), (4, -15), (4, 15))  # suba previa corta; picos 1100, cuello 1040, altura 60


def patrones(cierres, volumenes=None, **cambios):
    d = con_volumen(cierres, volumenes or [None] * len(cierres))
    r = pedir({**PATRON, **cambios}, d, tecnica="patrones_precio")
    assert r["estado"] == "VALIDO", r["motivo"]
    json.dumps(r)
    return r["resultado"]


def techo(*despues):
    return next(p for p in patrones([*DOBLE_TECHO, 1080, 1060, *despues])["patrones"] if p["tipo"] == "DOBLE_TECHO")


@pytest.mark.parametrize(("despues", "estado"), [
    ((1041,), "FORMANDO"),
    ((1040,), "FORMANDO"),  # tocar el cuello no es cruzarlo
    ((1039,), "RUPTURA"),
    ((1039, 1041), "FORMANDO"),  # cruzó sin confirmar y volvió: no pasó nada
    ((1039, 1041, 1039), "RUPTURA"),  # los dos cierres tienen que ser seguidos
    ((1039, 1038), "CONFIRMADO"),  # dos cierres seguidos
    ((1029,), "CONFIRMADO"),  # 1 % de una vez
    ((1029, 1040), "CONFIRMADO"),  # vuelve hasta el cuello sin pasarlo: es normal (p. 106)
    ((1029, 1041), "SUSPENDIDO"),
    ((1029, 1041, 1038), "CONFIRMADO"),  # la vuelta no prosperó
    ((1029, 1041, 1042), "FALLIDO"),
    ((1029, 1051), "FALLIDO"),
    ((1029, 1051, 1020, 1015), "FALLIDO"),  # fallar es definitivo
])
def test_estados_del_patron(despues, estado):
    p = techo(*despues)
    assert p["estado"] == estado
    assert (p["objetivo"] is not None) == p["apto"] == (estado == "CONFIRMADO")


def test_el_que_ya_llego_a_su_objetivo_no_falla_despues():
    p = techo(1029, 1000, 975, 1000, 1045, 1055)
    assert p["estado"] == "CONFIRMADO" and p["objetivo_alcanzado"] is True and p["objetivo"]["valor"] == 980


def test_el_objetivo_sale_de_la_primera_ruptura_y_no_de_la_confirmacion():
    p = techo(1039, 1038)
    assert p["ruptura"] < p["confirmacion"] and p["objetivo"]["valor"] == 980


def test_en_el_dia_dos_cierres_no_alcanzan():
    d = intradia([*DOBLE_TECHO, 1080, 1060, 1039, 1038, 1037])
    r = ejecutor.ejecutar({"tecnica": "patrones_precio", "parametros": PATRON, "corte": f"{CORTE[:10]}T17:00:00-03:00",
                           "instrumento": INSTRUMENTO, "datos": d}, "5min")
    assert r["resultado"]["activo"]["estado"] == "RUPTURA", r


def test_un_patron_mas_bajo_que_la_tolerancia_no_se_informa():
    assert patrones([1000, 1004, 1008, 1004, 1000, 1004, 1008, 1004, 999, 998])["patrones"] == []


def test_sin_tendencia_previa_no_hay_objetivo():
    # picos 1180 y 1240 con valles 1120 y 1180: venía subiendo
    sube = [*zigzag((4, -10), (4, 20), (4, -15), (4, 30), (4, -15), (4, 15), (4, -20), inicio=1140), 1155]
    baja = [*zigzag((4, -10), (4, 20), (4, -40), (4, 30), (4, -15), (4, 15), (4, -20), inicio=1240), 1055]
    def ultimo(cierres):
        return [p for p in patrones(cierres)["patrones"] if p["tipo"] == "DOBLE_TECHO"][-1]
    a, b = ultimo(sube), ultimo(baja)
    assert (a["tendencia_previa"], a["apto"]) == ("SI", True)
    assert b["estado"] == "CONFIRMADO" and (b["tendencia_previa"], b["apto"], b["objetivo"]) == ("NO", False, None)
    assert b["motivos"] == ["no había una tendencia previa que revertir"]
    assert techo(1029)["tendencia_previa"] == "NO_MEDIBLE"  # no se puede saber: se informa y no se descarta


def test_volumen_en_la_ruptura_obliga_solo_a_los_alcistas():
    alza = zigzag((4, -25), (4, 15), (4, -15), (5, 15), inicio=1100)  # pisos 1000, cuello 1060
    baja = [2100 - c for c in alza]
    n = len(alza)
    flojo, fuerte = [100] * n, [100] * (n - 1) + [300]
    def uno(cierres, v):
        return patrones(cierres, v, dias=5)["patrones"][-1]
    assert (uno(alza, flojo)["volumen"], uno(alza, flojo)["apto"]) == ("NO_CONFIRMA", False)
    assert uno(alza, flojo)["motivos"] == ["la ruptura no vino con más volumen"] and uno(alza, flojo)["objetivo"] is None
    assert (uno(alza, fuerte)["volumen"], uno(alza, fuerte)["objetivo"]["valor"]) == ("CONFIRMA", 1120)
    assert (uno(baja, flojo)["volumen"], uno(baja, flojo)["apto"]) == ("NO_CONFIRMA", True)  # en un techo ayuda, no es indispensable
    assert (uno(alza, [None] * n)["volumen"], uno(alza, [None] * n)["apto"]) == ("SIN_DATOS", True)


def test_uno_formandose_no_tapa_al_confirmado_y_un_fallido_nunca_manda():
    def p(estado, apto=False, alcanzado=False):
        return {"estado": estado, "apto": apto, "objetivo_alcanzado": alcanzado}
    bueno, nuevo, fallido, cumplido = p("CONFIRMADO", True), p("FORMANDO"), p("FALLIDO"), p("CONFIRMADO", True, True)
    assert pp.elegir([bueno, nuevo, fallido]) is bueno
    assert pp.elegir([cumplido, nuevo]) is nuevo and pp.elegir([nuevo, fallido]) is nuevo
    assert pp.elegir([fallido]) is None and pp.elegir([]) is None


def test_el_estado_en_un_corte_no_depende_de_lo_que_vino_despues():
    cierres = [*DOBLE_TECHO, 1080, 1060, 1029, 1041, 1042]
    antes = [techo(*cierres[len(DOBLE_TECHO) + 2:n])["estado"] for n in range(len(DOBLE_TECHO) + 3, len(cierres) + 1)]
    assert antes == ["CONFIRMADO", "SUSPENDIDO", "FALLIDO"]


def test_el_motor_mecanico_solo_usa_patrones_aptos():
    def tecnicas(p):
        return [{"tecnica": "patrones_precio", "marco": "1D", "resultado": {"activo": p}}]
    apto, fallido = techo(1029), techo(1029, 1041, 1042)
    assert [n[0] for n in mecanico.niveles(tecnicas(apto))] == [980] and mecanico.direccion(tecnicas(apto))[2]
    assert mecanico.niveles(tecnicas(fallido)) == [] and mecanico.direccion(tecnicas(fallido))[2] == []


def test_faltan_parametros():
    for falta in ("ruptura_pct", "cierres"):
        r = pedir({**PATRON, falta: None}, con_volumen(DOBLE_TECHO, [1] * len(DOBLE_TECHO)), tecnica="patrones_precio")
        assert r["codigo"] == "PARAMETRO_AUSENTE"


@pytest.mark.skipif(not shutil.which("node"), reason="hace falta Node para comparar con el gráfico")
def test_el_grafico_dibuja_el_mismo_patron_que_la_tecnica():
    casos = []
    for k in range(300):
        rng = Random(k)
        v = [10000]
        for _ in range(rng.randint(30, 200)):
            v.append(max(5000, round(v[-1] * (1 + rng.gauss(0, 0.012)))))
        casos.append({"v": v, "vol": [rng.randint(1, 100) for _ in v], "seguidos": rng.choice([2, None])})
    archivo = Path(__file__).resolve().parents[1] / "frontend" / "src" / "patrones.ts"
    codigo = (f"import {{pricePattern}} from {json.dumps(archivo.as_uri())};"
              "let t='';for await(const c of process.stdin)t+=c;"
              "console.log(JSON.stringify(JSON.parse(t).map(c=>pricePattern(c.v,3,1,1,c.seguidos,c.vol,10))));")
    r = subprocess.run(["node", "--experimental-strip-types", "--input-type=module", "-e", codigo], input=json.dumps(casos),
                       capture_output=True, text=True, timeout=60, check=False)
    if "bad option" in r.stderr:
        pytest.skip("esta versión de Node no lee TypeScript")
    assert r.returncode == 0, r.stderr
    estados = set()
    for c, g in zip(casos, json.loads(r.stdout), strict=True):
        p = pp.elegir(pp.buscar(c["v"], 3, 1, 1, c["seguidos"], c["vol"], 10))
        assert (p is None) == (g is None)
        if p:
            estados.add(p["estado"])
            assert (p["indices"], p["estado"], p["motivos"], p["objetivo_alcanzado"]) == (g["idx"], g["estado"], g["motivos"], g["alcanzado"])
            assert p["objetivo"] == pytest.approx(g["objetivo"]) if p["objetivo"] is not None else g["objetivo"] is None
    assert len(estados) >= 3
