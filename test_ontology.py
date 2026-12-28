import unittest
from semantic import Context, fixture
from revenue_scope import report, scoped_query, catalog, R


class Revenue(unittest.TestCase):
    def setUp(self):
        self.db = fixture()
        self.addCleanup(self.db.close)
        self.ctx = Context("atlas", "analyst")

    def run_metric(self, q="net revenue", cat="equipment", **kw):
        return report(self.db, self.ctx, q, cat, **kw)

    def test_diamond(self):
        r = self.run_metric()
        self.assertEqual(r["rows"], [(220,)])
        self.assertEqual(len(r["paths"][1]), 2)
        self.assertEqual(set(r["paths"]), {1, 2})
        self.assertEqual(sum([130, 130, 90]), 350)

    def test_change_without_sql(self):
        g = catalog()
        g.add((R.setup, R.directParent, R.equipment))
        self.assertEqual(self.run_metric(graph=g)["rows"], [(290,)])
        self.assertEqual(self.run_metric(cat="headset")["rows"], [(130,)])

    def test_tenant(self):
        self.ctx = Context("cedar", "analyst")
        self.assertEqual(self.run_metric()["rows"], [(500,)])

    def test_guard(self):
        for ctx in [Context("atlas", "support"), Context("other", "analyst")]:
            self.ctx = ctx
            with self.assertRaises(PermissionError):
                self.run_metric()

    def test_ambiguous(self):
        with self.assertRaises(ValueError):
            self.run_metric("revenue")
        with self.assertRaises(ValueError):
            self.run_metric(cat="garbage")

    def test_cycle(self):
        g = catalog()
        g.add((R.equipment, R.directParent, R.headset))
        with self.assertRaises(ValueError):
            self.run_metric(graph=g)

    def test_coverage(self):
        for a in [{"1": "speaker"}, {"1": "bad", "2": "speaker", "3": "setup"}]:
            with self.assertRaises(ValueError):
                self.run_metric(assignments=a)

    def test_dialects(self):
        q, args = scoped_query(self.ctx, "refunds in west", [2, 1, 1], "snowflake")
        self.assertEqual(args, (1, 2, "atlas", "west"))
        self.assertEqual(q.count("%s"), 4)
        self.assertEqual(
            self.run_metric("gross revenue by region")["rows"], [("west", 240)]
        )
        self.assertEqual(self.run_metric("order count", cat="portable")["rows"], [(1,)])
        self.assertEqual(
            self.db.execute(*scoped_query(self.ctx, "order count", [])).fetchall(),
            [(0,)],
        )
