"""Proyección gráfica del catálogo: no requiere DB, IA ni conectividad."""
import json
import unittest
from pathlib import Path

from backend.grafico_tecnicas import declaradas, hasta_barra, preparar

FICHAS = Path(__file__).resolve().parents[1] / "docs" / "estrategias"


def ficha(autor):
    return json.loads((FICHAS / f"{autor}.json").read_text(encoding="utf-8"))


def empresa():
    precios = [20000 + (i % 13 - 6)*33 + i*2 for i in range(91)]
    return {"symbol": "TEST", "prices": precios, "annual": [19000+i*10 for i in range(250)] + [precios[-1]],
            "volume": [100]*91, "volume_source": "SIMULADO", "volume_day": [(i+1)*100 for i in range(91)],
            "lows": [p-20 for p in precios], "highs": [p+20 for p in precios],
            "previas": {"10min": [[19000+i*2,18980+i*2,19020+i*2] for i in range(100)],
                        "60min": [19000+i*10 for i in range(80)]}}


class GraficoTecnicas(unittest.TestCase):
    def test_seleccion_del_autor(self):
        elder = declaradas(ficha("elder"), {})
        self.assertNotIn("medias_moviles", {t["module"] for t in elder})
        self.assertEqual({t["id"] for t in elder}, {"marea","estocastico","barra_previa","canal"})
        self.assertIn("medias_moviles", {t["module"] for t in declaradas(ficha("murphy"), {})})
        connors = next(t for t in declaradas(ficha("connors"), {}) if t["module"]=="medias_moviles")
        self.assertEqual(connors["params"]["periodos"], [200])
        self.assertEqual(next(t for t in declaradas(ficha("murphy"), {"tecnica.medias_moviles.periodos":[10,30]}) if t["module"]=="medias_moviles")["params"]["periodos"], [10,30])

    def test_alternativa_exclusiva_y_marcos(self):
        e = ficha("elder")
        for alterna in ("estocastico","elder_ray","williams_r","indice_fuerza"):
            declaracion = declaradas(e, {"elder.oscilador":alterna})
            self.assertEqual({t["id"] for t in declaracion}, {"marea",alterna,"barra_previa","canal"})
        self.assertEqual(next(t for t in declaradas(e,{}) if t["id"]=="marea")["frames"], ["60min"])

    def test_calcula_marea_canal_y_estocastico_sin_futuro(self):
        a = empresa()
        r = preparar(ficha("elder"), {}, a, "2026-12-14 11:30")
        self.assertTrue(any("Marea" in l["label"] for l in r["overlays"]),r["missing"])
        self.assertTrue(any("Canal" in l["label"] for l in r["overlays"]),r["missing"])
        self.assertEqual([o["id"] for o in r["oscillators"]],["estocastico:10min"])
        for l in r["overlays"] + [x for o in r["oscillators"] for x in o["series"]]:
            self.assertTrue(all(i<=12 for i,_ in l["points"]))
        b={**a,"prices":a["prices"][:13]+[999999]*78,"highs":a["highs"][:13]+[999999]*78}
        self.assertEqual(r,preparar(ficha("elder"), {}, b, "2026-12-14 11:30"))
        self.assertEqual(len(a["prices"]),91)

    def test_macd_sustituye_ema_y_williams_sustituye_estocastico(self):
        r=preparar(ficha("elder"), {"elder.oscilador":"williams_r","tecnica.marea.indicador":"macd"}, empresa(), "2026-12-14 12:30")
        self.assertFalse(any("Marea" in l["label"] for l in r["overlays"]))
        self.assertEqual({o["id"] for o in r["oscillators"]},{"marea:60min","williams_r:10min"})

    def test_recorte_no_usa_maximos_volumen_ni_cierre_futuro(self):
        a=empresa()
        b=hasta_barra(a,3)
        self.assertEqual(b["annual"][-1],a["prices"][3])
        for k in ("prices","volume","volume_day","lows","highs"):
            self.assertEqual(b[k],a[k][:4])


if __name__=="__main__":
    unittest.main()
