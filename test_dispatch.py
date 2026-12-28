import random
import tempfile
import unittest
from pathlib import Path

from dispatch.agent import investigate, scripted
from dispatch.engine import ROOT, Stream, parse, read

EVENTS = [parse(line) for line in (ROOT / "events.jsonl").read_text().splitlines()]


def replay(events):
    s = Stream()
    for e in events:
        s.apply(e)
    return s


class Operations(unittest.TestCase):
    def test_timeline(self):
        s = replay(EVENTS[:11])
        self.assertEqual(s.decision(), {"status": "waiting"})
        for e, (change, total, staged) in zip(
            EVENTS[11:],
            [
                ("updated", 800000, 800000),
                ("updated", 800000, 480000),
                ("duplicate", 800000, 480000),
                ("late", 800000, 480000),
                ("updated", 1040000, 720000),
                ("updated", 1040000, 240000),
            ],
            strict=True,
        ):
            self.assertEqual(s.apply(e), change)
            d = s.decision()
            self.assertEqual((d["exposure_usd"], d["staged_usd"]), (total, staged))
        self.assertEqual(d["naive_usd"], 1520000)

    def test_delivery_permutations(self):
        reference = read()
        for seed in range(100):
            self.assertEqual(
                replay(random.Random(seed).sample(EVENTS, len(EVENTS))).decision(),
                reference,
            )

    def test_isolation(self):
        self.assertEqual(read(site="east"), {"status": "waiting"})
        self.assertEqual(
            read(), replay(e for e in EVENTS if e.site == "west").decision()
        )

    def test_conflict_requires_newer_revision(self):
        s = replay(EVENTS)
        self.assertEqual(
            s.apply(EVENTS[-1].model_copy(update={"state": "departed"})), "conflict"
        )
        self.assertEqual(s.decision()["status"], "review")
        s.apply(EVENTS[-1].model_copy(update={"revision": 3}))
        self.assertEqual(s.decision()["staged_usd"], 240000)

    def test_missing_scan_or_line(self):
        for idx in (6, 10):
            result = replay(EVENTS[:idx] + EVENTS[idx + 1 :]).decision()
            self.assertEqual(result["status"], "review")
            self.assertNotIn("exposure_usd", result)

    def test_ambiguous_rack(self):
        s = replay(EVENTS)
        s.apply(EVENTS[5].model_copy(update={"key": "L9"}))
        self.assertEqual(s.decision()["status"], "review")

    def test_equal_priced_lines(self):
        s = replay(EVENTS)
        s.apply(EVENTS[6].model_copy(update={"revision": 2, "usd": 480000}))
        self.assertEqual(s.decision()["exposure_usd"], 1200000)


class AgentCases(unittest.IsolatedAsyncioTestCase):
    async def test_large_incident_requires_review(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "feed"
            path.write_text(
                (ROOT / "events.jsonl").read_text()
                + "".join(
                    EVENTS[0].model_copy(update={"key": f"Z{i}"}).model_dump_json()
                    + "\n"
                    for i in range(100)
                )
            )
            self.assertEqual(
                (await investigate(scripted(), path))["reason"],
                "evidence exceeds agent budget",
            )

    async def test_denied(self):
        self.assertEqual(
            await investigate(scripted(), role="guest"), {"status": "denied"}
        )

    async def test_action_queue(self):
        d = await investigate(scripted())
        self.assertEqual(d["status"], "human review required", d)
        self.assertEqual(d["tools"], ["trace_lot", "shipment_state"])
        self.assertEqual(
            (d["request_hold"], d["escalate"], d["monitor"]),
            (["S103"], ["S102"], ["S101"]),
        )

    async def test_invalid_plans(self):
        skipped = scripted()
        skipped.tools = iter(["shipment_state"])
        for model in (
            scripted(exposure_usd=1520000),
            scripted(request_hold=["S102", "S103"], escalate=[]),
            skipped,
        ):
            d = await investigate(model)
            self.assertEqual(
                d, {"status": "review", "reason": "OutputGuardrailTripwireTriggered"}
            )

    async def test_scan_during_run(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "events"
            path.write_bytes((ROOT / "events.jsonl").read_bytes())
            model = scripted()
            original = model.get_response

            async def respond(*args, **kwargs):
                result = await original(*args, **kwargs)
                if model.turn == 3:
                    with path.open("a") as f:
                        f.write(
                            EVENTS[10]
                            .model_copy(update={"revision": 2, "state": "departed"})
                            .model_dump_json()
                            + "\n"
                        )
                return result

            model.get_response = respond
            d = await investigate(model, path)
            self.assertEqual(
                d, {"status": "review", "reason": "OutputGuardrailTripwireTriggered"}
            )
