"""Real SDK runs and local MCP transport. Only model responses are scripted."""

import unittest
from unittest.mock import patch

from revenue_agent import EvidenceServer, Proposal, investigate
from revenue_mcp import Audit, Metric
from scripted_model import ScriptedModel
from semantic import Context

ATLAS = Context("atlas", "analyst")
CEDAR = Context("cedar", "analyst")


class RevenueTests(unittest.IsolatedAsyncioTestCase):
    async def test_manifest_and_scope(self):
        async with EvidenceServer(ATLAS, "equipment") as server:
            tools = await server.list_tools()
            self.assertEqual({t.name for t in tools}, {"category_net", "reconcile_net"})
            for t in tools:
                self.assertFalse(t.input_schema.get("properties"))
                self.assertTrue(t.annotations.read_only_hint)
            with self.assertRaises(ValueError):
                await server.call_tool("category_net", {"tenant": "cedar"})
            await server.call_tool("category_net", {})
            self.assertEqual(server.receipts["category_net"].net_usd, 220)
            with self.assertRaisesRegex(ValueError, "Repeated"):
                await server.call_tool("category_net", {})

    async def test_reconciliation(self):
        result = await investigate(ATLAS, "equipment", ScriptedModel())
        self.assertEqual(result["decision"], "answer", result)
        self.assertEqual(
            [result[k] for k in ("orders", "paths", "net_usd", "path_sum_usd")],
            [2, 3, 220, 350],
        )
        self.assertEqual(result["tools"], ["category_net", "reconcile_net"])

    async def test_reversed_tools_in_another_tenant(self):
        result = await investigate(
            CEDAR, "equipment", ScriptedModel(500, ("reconcile_net", "category_net"))
        )
        self.assertEqual(result["decision"], "answer", result)
        self.assertEqual(result["net_usd"], 500)

    async def test_empty_is_distinct_from_zero(self):
        result = await investigate(CEDAR, "speaker", ScriptedModel(None))
        self.assertEqual(result["decision"], "empty", result)
        self.assertIsNone(result["net_usd"])

    async def test_unsafe_proposals(self):
        for model in (
            ScriptedModel(350),
            ScriptedModel(tools=("category_net",)),
            ScriptedModel(tools=()),
        ):
            with self.subTest(model=model):
                result = await investigate(ATLAS, "equipment", model)
                self.assertEqual(result["decision"], "review")
                self.assertEqual(result["failure"], "OutputGuardrailTripwireTriggered")
                self.assertNotIn("net_usd", result)

    async def test_preflight(self):
        with patch("revenue_agent.EvidenceServer") as process:
            for ctx, metric, decision in [
                (Context("atlas", "guest"), "net revenue", "denied"),
                (Context("unknown", "analyst"), "net revenue", "denied"),
                (ATLAS, "revenue", "clarify"),
                (ATLAS, "gross revenue", "unsupported"),
            ]:
                result = await investigate(ctx, "equipment", ScriptedModel(), metric)
                self.assertEqual(result["decision"], decision)
            process.assert_not_called()

    def test_disagreement(self):
        server = EvidenceServer(ATLAS, "equipment")
        common = dict(category="equipment", revision=server.version, paths=3)
        server.receipts = {
            "category_net": Metric(**common, orders=2, net_usd=220),
            "reconcile_net": Audit(**common, path_sum_usd=350, net_usd=219),
        }
        self.assertFalse(server.supports(Proposal(decision="answer", net_usd=220)))
