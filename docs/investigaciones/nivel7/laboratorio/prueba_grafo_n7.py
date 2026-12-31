"""Prueba aislada N7. Datos empresariales seleccionados manualmente de fuentes públicas.
TODOS los acontecimientos son hipotéticos. No es software productivo ni predice precios.
Python 3.10+; sin paquetes externos; ejecutar python prueba_grafo_n7.py.
"""
from dataclasses import dataclass
from collections import deque, defaultdict
from datetime import date
import unittest

SOURCES = {
    "edn": "https://www.sec.gov/Archives/edgar/data/1395213/000129281426002270/ednform20f_2025.htm",
    "ypf": "https://www.sec.gov/Archives/edgar/data/904851/000119312526126363/d95578d20f.htm",
    "aluar": "https://www.aluar.com.ar/assets/admin/archivos/menu_principal/pdf/132/Reporte-sostenibilidad-2024-2025.pdf",
    "nvda": "https://www.sec.gov/Archives/edgar/data/1045810/000104581026000021/nvda-20260125.htm",
    "nvda_q": "https://www.sec.gov/Archives/edgar/data/1045810/000104581026000101/nvda-20261025.htm",
    "wd": "https://www.wikidata.org/wiki/Q2843192",
    "azure": "https://azure.microsoft.com/en-us/blog/microsoft-and-nvidia-accelerate-ai-development-and-performance/",
    "enre": "https://www.argentina.gob.ar/enre/competencias-del-enre/distribucion",
}
COMPANIES = {"EDN", "YPF", "ALUA", "NVDA", "TSMC", "SAMSUNG", "MSFT", "EDESUR"}
AS_OF = date(2026,12,31)

@dataclass(frozen=True)
class Edge:
    src: str
    kind: str
    dst: str
    source: str
    known: date
    valid_to: date | None = None

def e(a,b,c,s,known=date(2026,12,31),until=None):
    return Edge(a,b,c,s,known,until)

# known = fecha conservadora de incorporación experimental, no fecha de vigencia del hecho.
# Relación geográfica se adjunta a la actividad específica en lugar de solo a la empresa.
EDGES = [
    e("EDN","operates","ar:distribucion_electrica","edn"),
    e("EDN","buys","electricidad_mayorista","edn"),
    e("EDN","regulated_by","ENRE","edn"),
    e("EDESUR","operates","ar:distribucion_electrica","enre"),
    e("YPF","sells","petroleo_crudo","ypf"),
    e("YPF","uses","petroleo_crudo","ypf"),
    e("ALUA","uses","alumina","aluar"),
    e("ALUA","uses","electricidad","aluar"),
    e("ALUA","sells","aluminio","aluar"),
    e("ALUA","operates","ar:generacion_electrica","aluar"),
    e("TSMC","supplies","NVDA","nvda"),
    e("SAMSUNG","supplies","NVDA","nvda"),
    e("NVDA","technology_dependency","MSFT","azure"),
    e("NVDA","sells_in","china:procesadores_avanzados","nvda_q"),
    # Asociación histórica documentada por Wikidata: no vigente.
    e("PAMPA","parent_of","EDN","wd",date(2026,12,31),date(2021,12,31)),
]
WATCH = {"EDN","YPF","ALUA","NVDA","MSFT"}  # TSMC y Samsung se conservan aunque no estén en seguimiento

@dataclass(frozen=True)
class Event:
    key: str      # Identificador canónico de acontecimiento, no de artículo.
    kind: str
    target: str
    published: date
    article: str
    # En un sistema real, autoridad, alcance legal, fechas de vigencia y evidencia son obligatorios.

@dataclass(frozen=True)
class Finding:
    company: str
    sign: str     # mecanismo económico potencial, nunca predicción del precio
    path: tuple
    conditions: str
    edge_sources: tuple

def active(edges, as_of):
    return [x for x in edges if x.known <= as_of and (x.valid_to is None or as_of <= x.valid_to)]

def analyze(events, edges=EDGES, as_of=AS_OF, max_hops=2):
    edges = active(edges,as_of)
    by_event = {}
    for event in events:
        if event.published <= as_of:
            # La resolución canónica de acontecimientos se presupone en esta prueba.
            prior = by_event.setdefault(event.key, (event, set()))
            if (prior[0].kind,prior[0].target)!=(event.kind,event.target):
                raise ValueError("identidad de evento contradictoria")
            prior[1].add(event.article)
    output={}
    for key,(ev,articles) in by_event.items():
        results=set()
        def add(edge,sign,conditions):
            results.add(Finding(edge.src,sign,(ev.target,edge.kind,edge.src),conditions,(edge.source,)))
        for edge in edges:
            if edge.dst!=ev.target: continue
            if ev.kind=="input_price_up" and edge.kind in {"uses","buys"}:
                add(edge,"-","Costo potencial; exposición neta, cobertura y traslado a precios sin validar.")
            elif ev.kind=="input_price_up" and edge.kind=="sells":
                add(edge,"+","Ingreso potencial; volumen, precio realizado y cobertura sin validar.")
            elif ev.kind=="rate_up" and edge.kind=="operates":
                add(edge,"+","Solo si la medida alcanza su concesión y mejora el margen regulado.")
            elif ev.kind=="export_restriction" and edge.kind=="sells_in":
                add(edge,"-","Solo si productos, exportador y jurisdicción están alcanzados por la norma.")
        if ev.kind=="supplier_disruption":
            if ev.target in COMPANIES:
                results.add(Finding(ev.target,"-",(ev.target,),"Interrupción operativa potencial; magnitud desconocida.",()))
            # Recorrido causal dirigido, relación proveedor -> cliente.
            q=deque([(ev.target,(ev.target,),(),0)])
            while q:
                node,path,sources,depth=q.popleft()
                if depth>=max_hops: continue
                for edge in edges:
                    if edge.src!=node or edge.kind not in {"supplies","technology_dependency"} or edge.dst in path: continue
                    newpath=path+(edge.kind,edge.dst)
                    newsrc=sources+(edge.source,)
                    results.add(Finding(edge.dst,"-",newpath,"Depende de inventario, sustitución y capacidad; no implica automáticamente caída.",newsrc))
                    q.append((edge.dst,newpath,newsrc,depth+1))
        signs=defaultdict(set)
        for f in results:
            if f.company in WATCH: signs[f.company].add(f.sign)
        output[key]={
            "articles": sorted(articles),
            "findings":sorted(results,key=lambda x:(x.company,x.sign,x.path)),
            "watch_summary":{c:("MIXTO" if len(v)>1 else "POTENCIAL "+next(iter(v))) for c,v in sorted(signs.items())},
        }
    return output

def event(kind,target,key="E",article="noticia A",published=AS_OF):
    return Event(key,kind,target,published,article)

class Pruebas(unittest.TestCase):
    def summary(self,kind,target,**kw):
        return analyze([event(kind,target)],**kw)["E"]["watch_summary"]
    def test_01_cost_alumina(self):
        self.assertEqual(self.summary("input_price_up","alumina"),{"ALUA":"POTENCIAL -"})
    def test_02_energia_no_contagio(self):
        self.assertEqual(self.summary("rate_up","ar:distribucion_electrica"),{"EDN":"POTENCIAL +"})
    def test_03_ypf_dos_roles(self):
        self.assertEqual(self.summary("input_price_up","petroleo_crudo"),{"YPF":"MIXTO"})
    def test_04_proveedor_no_seguido(self):
        self.assertEqual(self.summary("supplier_disruption","TSMC"),{"MSFT":"POTENCIAL -","NVDA":"POTENCIAL -"})
    def test_05_restriccion_acotada(self):
        self.assertEqual(self.summary("export_restriction","china:procesadores_avanzados"),{"NVDA":"POTENCIAL -"})
    def test_06_sector_no_causal(self):
        self.assertEqual(self.summary("input_price_up","tecnologia"),{})
    def test_07_duplicados(self):
        a=event("input_price_up","alumina")
        b=event("input_price_up","alumina",article="noticia B")
        o=analyze([a,a,b])["E"]
        self.assertEqual(len(o["findings"]),1)
        self.assertEqual(o["articles"],["noticia A","noticia B"])
    def test_08_futuro_no_visible(self):
        self.assertEqual(analyze([event("rate_up","ar:distribucion_electrica",published=date(2027,1,1))]),{})
        self.assertEqual(analyze([event("rate_up","ar:distribucion_electrica",published=date(2026,12,30))],as_of=date(2026,12,30))["E"]["watch_summary"],{})
    def test_09_arista_vencida(self):
        self.assertFalse(any(x.kind=="parent_of" for x in active(EDGES,AS_OF)))
    def test_10_ciclo_y_limite(self):
        cycle=EDGES+[e("NVDA","supplies","TSMC","nvda"),e("NVDA","supplies","ACME","nvda")]
        a=analyze([event("supplier_disruption","TSMC")],edges=cycle,max_hops=1)["E"]
        self.assertEqual(len(a["findings"]),2)
        b=analyze([event("supplier_disruption","TSMC")],edges=cycle,max_hops=2)["E"]
        self.assertEqual(len(b["findings"]),4) # no regresar a TSMC
    def test_11_evento_incompatible(self):
        with self.assertRaises(ValueError):
            analyze([event("rate_up","ar:distribucion_electrica"),event("input_price_up","alumina")])
    def test_12_two_hop_provenance(self):
        r=analyze([event("supplier_disruption","TSMC")])["E"]
        msft=next(f for f in r["findings"] if f.company=="MSFT")
        self.assertEqual(msft.path,("TSMC","supplies","NVDA","technology_dependency","MSFT"))
        self.assertEqual(msft.edge_sources,("nvda","azure"))
        self.assertNotIn("MSFT",self.summary("supplier_disruption","TSMC",max_hops=1))
    def test_13_alias_de_instrumentos(self):
        mapping={("BYMA","EDN"):"EDN",("NYSE","EDN"):"EDN",("BYMA","NVDA"):"NVDA",("NASDAQ","NVDA"):"NVDA"}
        self.assertEqual(len({mapping[x] for x in mapping}),2)
        self.assertNotEqual(mapping[("BYMA","EDN")],mapping[("BYMA","NVDA")])

if __name__=="__main__":
    suite=unittest.defaultTestLoader.loadTestsFromTestCase(Pruebas)
    result=unittest.TextTestRunner(verbosity=2).run(suite)
    if not result.wasSuccessful(): raise SystemExit(1)
    for k,t in [("input_price_up","alumina"),("rate_up","ar:distribucion_electrica"),("input_price_up","petroleo_crudo"),("supplier_disruption","TSMC"),("export_restriction","china:procesadores_avanzados")]:
        r=analyze([event(k,t)])["E"]
        print(f"{k} {t}: {r['watch_summary']}")
        for f in r["findings"]:
            print("   ", " -> ".join(f.path), f.sign, f.conditions)
