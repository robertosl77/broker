"""Regresiones I-011/I-012 sin proveedores externos ni órdenes."""
import unittest
from datetime import date
from decimal import Decimal

import sqlalchemy as sa

from backend.store import accounts, news_graph_versions, news_research_tasks
from backend.news_subgraph import subgraph
from backend.corporate_events import verify_event, adjustment_factor


class NewsAcceptance(unittest.TestCase):
    def setUp(self):
        self.db = sa.create_engine("sqlite://")
        for table in (accounts, news_graph_versions, news_research_tasks):
            table.create(self.db)
        self.c = self.db.connect()
        self.addCleanup(self.db.dispose)
        self.addCleanup(self.c.close)
        for account in ("a", "b"):
            self.c.execute(accounts.insert().values(
                id=account, google_sub=account, email=account+"@example.invalid"))
        self.graph = dict(nodes=[
            dict(id="company", sources=[0]),
            dict(id="sector", sources=[0]),
            dict(id="event", sources=[0])],
            edges=[{"from":"company","to":"sector","sources":[0]},
                   {"from":"sector","to":"event","sources":[0]}],
            sources=[dict(url="https://example.invalid", publishedAt=None)],
            impacts=[], evidence=[])
        for version, at in ((1, 1000), (2, 3000)):
            self.c.execute(news_graph_versions.insert().values(
                account_id="a", version=version, incorporated_at=at, data=self.graph))

    def query(self, account="a", cutoff=2000, depth=2):
        return subgraph(self.c, account, "TEST", ["company"],
                        [("instrument","TEST")], 0, cutoff, depth, 10)

    def test_indirect_context_and_historical_cut(self):
        result = self.query()
        self.assertEqual(result["graphVersion"], 1)
        self.assertEqual({n["id"] for n in result["nodes"]},
                         {"company","sector","event"})
        self.assertIsNone(result["sources"][0]["publishedAt"])
        self.assertEqual(result["coverage"]["status"], "partial")

    def test_account_isolation_and_no_future(self):
        self.assertIsNone(self.query("b")["graphVersion"])
        self.assertIsNone(self.query(cutoff=500)["graphVersion"])

    def test_depth_omission(self):
        result = self.query(depth=1)
        self.assertEqual(result["depthBoundary"], ["event"])

    def test_failed_or_future_research_does_not_cover(self):
        for start, end, status, completed in (
            (0,1000,"failed",None), (1000,2000,"completed",3000)):
            self.c.execute(news_research_tasks.insert().values(
                account_id="a", flow="historical", scope_kind="instrument",
                scope_key="TEST", window_start=start, window_end=end,
                status=status, completed_at=completed, graph_version=1))
        self.assertEqual(self.query()["coverage"]["missing"],
                         [dict(scopeKind="instrument",scopeKey="TEST",start=0,end=2000)])


class CorporateAcceptance(unittest.TestCase):
    def test_split_requires_independent_confirmation(self):
        event = dict(instrument="TEST",kind="split",factor="10",
                     announcementDate="2026-01-01",effectiveDate="2026-02-01")
        record = dict(event, provider="authorized", observedAt=1000,
                      url="https://example.invalid",status="confirmed")
        cut = date(2026,2,2)
        for records in ([], [dict(record, observedAt=3000)],
                        [dict(record, provider="news-ai")]):
            result = verify_event(event,records,{"authorized"},2000,1)
            self.assertIsNone(adjustment_factor(result,False,cut))
        result = verify_event(event,[record],{"authorized"},2000,1)
        self.assertEqual(adjustment_factor(result,False,cut),Decimal("0.1"))
        self.assertIsNone(adjustment_factor(result,True,cut))
        self.assertIsNone(adjustment_factor(result,None,cut))
        self.assertIsNone(adjustment_factor(result,False,date(2026,1,31)))


if __name__ == "__main__":
    unittest.main()
