"""I-067: métricas diagnósticas; ningún proveedor, datos de cuenta ni órdenes."""

import copy
import unittest
from datetime import date

from backend.news_quality import graph_quality


class NewsQualityTests(unittest.TestCase):
    def setUp(self):
        self.graph = {
            "nodes": [
                {"id": "e1", "label": "Empresa Ejemplo", "kind": "empresa", "sources": [0]},
                {"id": "e2", "label": "Sector Ejemplo", "kind": "sector",
                 "eventDate": "2026-01-02", "sources": [0]},
                {"id": "e3", "label": "Institución Ejemplo", "kind": "contexto", "sources": [1]},
                {"id": "h1", "label": "Anuncio", "kind": "noticia",
                 "eventDate": "2026-01-02", "sources": [0]},
                {"id": "h2", "label": "Anuncio", "kind": "noticia",
                 "eventDate": "2026-02-30", "sources": [1]},
                {"id": "h3", "label": "Contexto temporal", "kind": "contexto",
                 "validFrom": "2026-01-01", "sources": [0]},
            ],
            "edges": [
                {"from": "e1", "to": "h1", "sources": [0]},
                {"from": "e1", "to": "e2", "sources": [0]},
            ],
            "impacts": [
                {"event": "h1", "affected": "e1", "direction": "positiva", "sources": [0]},
                {"event": "e2", "affected": "e1", "direction": "negativa", "sources": [1]},
            ],
            "sources": [
                {"url": "https://example.test/article", "publishedAt": "2026-01-02"},
                {"url": "https://vertexaisearch.cloud.google.com/grounding-api-redirect/example"},
            ],
            "evidence": [],
        }

    def test_separates_date_metrics_for_entities_and_events(self):
        quality = graph_quality(self.graph)
        self.assertEqual(quality["nodes"], 6)
        # Métrica antigua: incluye la entidad y la fecha inválida, por compatibilidad.
        self.assertEqual(quality["nodesWithEventDate"], 3)
        self.assertEqual(quality["percentEventDateKnown"], 50.0)
        entities = quality["qualityByCategory"]["entity"]
        self.assertEqual(entities["nodes"], 3)
        self.assertIsNone(entities["percentTemporalEventDateKnown"])
        self.assertEqual(quality["entitiesWithEventDate"], 1)
        news = quality["qualityByKind"]["noticia"]
        self.assertEqual(news["temporalNodesWithEventDate"], 1)
        self.assertEqual(news["percentTemporalEventDateKnown"], 50.0)
        self.assertEqual(quality["qualityByCategory"]["event"]["temporalNodes"], 3)
        self.assertEqual(quality["qualityByCategory"]["event"]["percentTemporalEventDateKnown"], 33.3)
        self.assertEqual(quality["invalidDateFields"]["nodes"]["eventDate"], 1)

    def test_publication_dates_are_declared_and_require_real_reference(self):
        quality = graph_quality(self.graph)
        self.assertEqual(quality["sourcesWithDeclaredPublicationDate"], 1)
        self.assertEqual(quality["percentSourcesWithDeclaredPublicationDate"], 50.0)
        self.assertEqual(quality["qualityByKind"]["noticia"]["temporalNodesWithDatedSource"], 1)
        self.assertEqual(quality["groundingRedirectReferences"], 1)
        self.graph["nodes"][3]["sources"] = [True, "0", -1, 2]
        quality = graph_quality(self.graph)
        self.assertEqual(quality["qualityByKind"]["noticia"]["temporalNodesWithDatedSource"], 0)
        self.assertEqual(quality["qualityByKind"]["noticia"]["nodesWithoutValidSource"], 1)
        self.assertEqual(quality["integrity"]["itemsWithInvalidSourceRefs"]["nodes"], 1)

    def test_integrity_and_impact_origins(self):
        quality = graph_quality(self.graph)
        self.assertEqual(quality["impactQuality"]["entityOrigins"], 1)
        self.assertEqual(quality["integrity"]["isolatedNodes"], 3)
        self.assertEqual(quality["integrity"]["isolatedTemporalNodes"], 2)
        self.assertEqual(quality["impactQuality"]["withoutExplicitRelation"], 0)
        self.graph["impacts"].append({"event": "h2", "affected": "e1", "sources": [0]})
        self.graph["edges"].append({"from": "missing", "to": "e1", "sources": [0]})
        self.graph["nodes"][4]["validFrom"] = "2026-03-01"
        self.graph["nodes"][4]["validTo"] = "2026-02-01"
        quality = graph_quality(self.graph)
        self.assertEqual(quality["integrity"]["isolatedNodes"], 2)
        self.assertEqual(quality["integrity"]["isolatedTemporalNodes"], 1)
        self.assertEqual(quality["integrity"]["danglingEdges"], 1)
        self.assertEqual(quality["integrity"]["nodesWithInvertedValidity"], 1)
        self.assertEqual(quality["impactQuality"]["withoutExplicitRelation"], 1)

    def test_empty_categories_and_future_dates(self):
        empty = graph_quality({})
        self.assertEqual(empty["percentEventDateKnown"], 0.0)
        self.assertIsNone(empty["qualityByCategory"]["event"]["percentTemporalEventDateKnown"])
        self.assertIsNone(empty["percentSourcesWithDeclaredPublicationDate"])
        self.assertIsNone(empty["futureDatedEvents"])
        self.assertEqual(graph_quality(self.graph, date(2026, 1, 1))["futureDatedEvents"], 1)
        self.assertEqual(graph_quality(self.graph, date(2026, 1, 2))["futureDatedEvents"], 0)

    def test_name_collisions_not_merges_and_no_mutation(self):
        original = copy.deepcopy(self.graph)
        quality = graph_quality(self.graph)
        self.assertEqual(quality["possibleDuplicates"], [["Anuncio", "Anuncio"]])
        self.assertEqual(quality["nameCollisionsByCategory"]["event"], [["Anuncio", "Anuncio"]])
        self.assertEqual(self.graph, original)


if __name__ == "__main__":
    unittest.main()
