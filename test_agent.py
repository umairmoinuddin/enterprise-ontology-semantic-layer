import json
import sqlite3
import unittest
from contextlib import closing
from pathlib import Path

from agent_tool import definition, invoke
from evaluate import compare
from semantic import Context, fixture
from revenue_scope import report


class AgentContract(unittest.TestCase):
    def setUp(self):
        self.db = fixture()
        self.addCleanup(self.db.close)
        self.ctx = Context("atlas", "analyst")
        self.args = {"metric": "net revenue", "category": "equipment"}

    def test_evidence(self):
        result = invoke(self.db, self.ctx, self.args)
        self.assertEqual((result["value"], result["proof_count"], result["orders"]),
                         (220, 3, 2))
        self.assertNotIn("paths", result)

    def test_host_scope(self):
        for name in ("tenant", "role", "sql", "order_ids"):
            self.assertEqual(invoke(self.db, self.ctx, {**self.args, name: "cedar"}),
                             {"status": "invalid_request"})
        for ctx in (Context("atlas", "support"), Context("unknown", "analyst")):
            self.assertEqual(invoke(self.db, ctx, self.args), {"status": "denied"})

    def test_clarification(self):
        result = invoke(self.db, self.ctx, dict(self.args, metric="revenue"))
        self.assertEqual(result["status"], "clarify")
        self.assertNotIn("value", result)

    def test_invalid_requests(self):
        for args in (None, [], {}, dict(self.args, category="unknown"),
                     dict(self.args, metric=["net revenue"]), dict(self.args, metric="SELECT 1")):
            self.assertEqual(invoke(self.db, self.ctx, args), {"status": "invalid_request"})

    def test_empty_category(self):
        ctx = Context("cedar", "analyst")
        result = invoke(self.db, ctx, dict(self.args, category="speaker"))
        self.assertEqual((result["status"], result["value"]), ("empty", None))

    def test_equal_amounts(self):
        with closing(sqlite3.connect(":memory:")) as db:
            db.executescript(Path(__file__).with_name("fixture.sql").read_text())
            db.execute("UPDATE demo_orders SET gross_usd=130 WHERE order_id=2")
            self.assertEqual(report(db, self.ctx, "net revenue", "equipment")["rows"],
                             [(260,)])

    def test_schema(self):
        params = definition()["parameters"]
        self.assertFalse(params["additionalProperties"])
        self.assertEqual(set(params["properties"]), {"category", "metric"})

    def test_recorded_evidence(self):
        run = compare()
        self.assertEqual(len(run["cases"]), 14)
        self.assertEqual(run["overcounts"], 2)
        self.assertEqual(json.loads(json.dumps(run)),
                         json.loads(Path(__file__).with_name("evidence.json").read_text()))
