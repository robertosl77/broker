"""Pruebas aisladas del rango direccional Elder, sin BD/IA/IOL."""
import unittest
from copy import deepcopy
from datetime import datetime, timedelta

from backend import seguimiento
from backend.nivel2 import contrato, elder
from backend.simulation_inputs import CIERRE_DEL_DIA
from backend.nivel3 import proponente_elder
from scripts.auditar_elder_n2 import CORTE, ESTRATEGIA, con, entrada_n2, fixture, sin


class TestAlcanceElder(unittest.TestCase):
    def preparar(self, marea="SUBE", reciente=1, intencion="COMPRA", bandera=True):
        d, r = fixture()
        p = d["ultimo"]["precio"]
        # Cierres de una media hora consecutiva terminando en p. La historia válida
        # permite contrastar exactamente el rango base de la decisión 198.
        fin = datetime.fromisoformat(CORTE)
        d["intradiaria"]["barras"] = [
            {"t": (fin - timedelta(minutes=5 * (20 - i))).isoformat(),
             "c": p - reciente * (20 - i) * 4 + (2 if i % 2 else 0)}
            for i in range(21)]
        d["alcance_historico"] = 0.002
        r = con(con(r, "marea", marea=marea), "canal", abajo=p // 2, arriba=2 * p)
        entrada = entrada_n2(d, CORTE, r, "estocastico", intencion)
        entrada["parametros"] = {**entrada["parametros"], "alcance_direccional": bandera}
        return entrada

    def escenario(self, entrada):
        salida = elder.interpretar(entrada)
        self.assertIsNone(contrato.validar_salida(salida, entrada))
        return salida["escenarios"][0]

    def test_direccion_acerca_un_extremo_y_aleja_el_opuesto(self):
        for marea, signo in (("SUBE", 1), ("BAJA", -1)):
            e = self.escenario(self.preparar(marea, signo))
            r = e["rango_proyectado"]
            self.assertEqual(r["sesgo"], signo * elder.SESGO_ALCANCE)
            self.assertGreater(signo * (r["minimo"] - r["simetrico"]["minimo"]), 0)
            self.assertGreater(signo * (r["maximo"] - r["simetrico"]["maximo"]), 0)
            self.assertEqual(r["fuente"], "histórica a esta hora")

    def test_lateral_desacuerdo_y_sin_cobertura_quedan_simetricos(self):
        for marea, signo in (("PLANA", 1), ("SUBE", -1), ("BAJA", 1), ("SUBE", 0)):
            ent = self.preparar(marea, signo)
            r = self.escenario(ent)["rango_proyectado"]
            self.assertEqual(r["sesgo"], 0)
            self.assertEqual((r["minimo"], r["maximo"]), (r["simetrico"]["minimo"], r["simetrico"]["maximo"]))
        ent = self.preparar()
        del ent["datos"]["intradiaria"]["barras"][-3]  # hueco reciente
        self.assertEqual(self.escenario(ent)["rango_proyectado"]["sesgo"], 0)

    def test_no_usa_barras_futuras(self):
        ent = self.preparar()
        antes = self.escenario(ent)["rango_proyectado"]
        ent["datos"]["intradiaria"]["barras"].append({"t": "2026-12-21T14:05:00-03:00", "c": 1})
        self.assertEqual(antes, self.escenario(ent)["rango_proyectado"])

    def test_sin_historico_conserva_volatilidad_y_cierre_efectivo(self):
        ent = self.preparar()
        del ent["datos"]["alcance_historico"]
        r = self.escenario(ent)["rango_proyectado"]
        self.assertIn("volatilidad", r["fuente"])
        ficha = CIERRE_DEL_DIA.set(14 * 60 + 5)
        try:
            cerca = self.escenario(ent)["rango_proyectado"]
            self.assertGreaterEqual(cerca["minimo"], r["minimo"])
            self.assertLessEqual(cerca["maximo"], r["maximo"])
        finally:
            CIERRE_DEL_DIA.reset(ficha)

    def test_canal_sigue_limitando_y_no_se_inventa_sin_canal(self):
        ent = self.preparar("BAJA", -1)
        p = ent["ultimo"]["precio"]
        ent["tecnicas"] = con(ent["tecnicas"], "canal", abajo=p - 1, arriba=p + 1)
        e = self.escenario(ent)
        self.assertEqual((e["rango_proyectado"]["minimo"], e["rango_proyectado"]["maximo"]), (p-1, p+1))
        ent["tecnicas"] = sin(ent["tecnicas"], "canal")
        self.assertNotIn("rango_proyectado", self.escenario(ent))

    def test_ambas_intenciones_y_campo_operativo_identico(self):
        for i in ("COMPRA", "VENTA"):
            ent = self.preparar(intencion=i)
            e = self.escenario(ent)
            a = deepcopy(ent)
            a["parametros"]["alcance_direccional"] = False
            previo = self.escenario(a)
            self.assertEqual({k: v for k, v in e.items() if k != "rango_proyectado"}, previo)
        ent = self.preparar(intencion="COMPRA")
        x = elder.interpretar(ent)
        a = deepcopy(ent)
        a["parametros"]["alcance_direccional"] = False
        for salida in (x, elder.interpretar(a)):
            e3 = {"intencion": "COMPRA", "ultimo": ent["ultimo"]["precio"], "corte": CORTE,
                  "proyeccion": salida, "lotes": [], "datos": ent["datos"],
                  "cartera": {"saldo_disponible": 100000000, "lotes": [], "ordenes_pendientes": []},
                  "config": {"nivel3.cantidad_maxima_compra": 1, "nivel3.comision_compra_pct": 0.6655,
                             "nivel3.comision_venta_pct": 0.6655},
                  "estrategia": ESTRATEGIA, "revision": None}
            if salida is x:
                primero = proponente_elder.proponer(e3)
            else:
                self.assertEqual(primero, proponente_elder.proponer(e3))

    def test_seguimiento_mide_simetrico_y_no_inventa_orden(self):
        ent = self.preparar()
        e = self.escenario(ent)
        entv = deepcopy(ent)
        entv["intencion"] = "VENTA"
        v = self.escenario(entv)
        rec = lambda x: {"recorrido": x["recorrido_temporal"], "direccion": x["direccion"], "motivos": x["fundamentos"]}
        p = seguimiento.proyeccion("X", "elder", CORTE, "2026-12-21 14:00", rec(e), rec(v))
        r = e["rango_proyectado"]
        actual = seguimiento.limitar_elder(p, r, CORTE, ent["ultimo"]["precio"])
        self.assertEqual(actual["minimo"]["precio"], r["minimo"])
        self.assertEqual(actual["maximo"]["precio"], r["maximo"])
        self.assertEqual(actual["simetrico"]["minimo"]["precio"], r["simetrico"]["minimo"])
        self.assertEqual(actual["simetrico"]["maximo"]["precio"], r["simetrico"]["maximo"])
        self.assertEqual(actual["puntos"], [])
        a = {"prices": [ent["ultimo"]["precio"]] * 91}
        m = seguimiento.medir_extremos(actual, a)
        self.assertIn("simetrico", m)
        self.assertIn("anterior", m)

    def test_validador_rechaza_rango_inconsistente(self):
        ent = self.preparar()
        s = elder.interpretar(ent)
        s["escenarios"][0]["rango_proyectado"]["minimo"] += 100000000
        self.assertIn("Rango", contrato.validar_salida(s, ent))

    def test_comparador_de_exportaciones_usa_solo_cortes_completos_y_no_inventa_alcance(self):
        from scripts.calibrar_alcance_elder import comparar
        texto = (
            "Broker · X, Acción · 2026-12-21, hasta las 18:00\n"
            "Estrategia: elder, la que usa Broker.\n"
            "12:30 | 100 | 100 | 100 | 1\n"
            "12:40 | 100 | 100 | 100 | 1\n"
            "13:00 | 100 | 100 | 100 | 1\n"
            "DECISIONES POR CORTE\n"
            "12:30\n  Previsto: alcista; mínimo 99, máximo 101\n"
            "  Con el cálculo anterior: mínimo 99, máximo 101\n"
            "  Desde el corte hasta el cierre: mínimo real 98, máximo real 102\n"
            "12:40\n  Previsto: alcista; mínimo 99, máximo 101\n"
            "  Con el alcance simétrico: mínimo 98, máximo 101\n"
            "  Desde el corte hasta el cierre: mínimo real 98, máximo real 102\n"
            "13:00\n  Previsto: alcista; mínimo 100, máximo 102\n"
            "  Con el alcance simétrico: mínimo 99, máximo 101\n"
            "  Desde el corte hasta ahora: mínimo real 99, máximo real 102\n"
        )
        filas, excluidos = comparar(texto)
        self.assertEqual((len(filas), excluidos), (1, 1))
        self.assertEqual(filas[0]["origen"], "registrado")
        self.assertEqual(filas[0]["anterior"], (9800, 10100))
        self.assertEqual(filas[0]["nuevo"], (9900, 10100))

    def test_sin_pronostico_mecanico_no_agrega_rango(self):
        ent = self.preparar()
        self.assertNotIn("rango_proyectado", elder.interpretar(ent, proyectar=False)["escenarios"][0])


if __name__ == "__main__":
    unittest.main()
