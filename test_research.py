import unittest
from functools import partial
from research.candidate import Candidate
from research.evaluate import verify, workloads, run
from dispatch.engine import Stream, ROOT, parse


class Research(unittest.TestCase):
    def test_correctness_before_speed(self):
        self.assertIsNone(verify(Candidate))
        self.assertIn("MES P4", verify(partial(Candidate, invalidate_factory=False)))

    def test_factory_revisions_and_receipts(self):
        work = workloads(91, 32)
        reference, _ = run(Stream, work)
        candidate, _ = run(Candidate, work)
        self.assertEqual(candidate, reference)

    def test_mutated_response_cannot_change_next_read(self):
        stream = Candidate()
        for line in (ROOT / "events.jsonl").read_text().splitlines():
            stream.apply(parse(line))
        d = stream.decision()
        d["paths"][0].clear()
        self.assertEqual(len(stream.decision()["paths"][0]), 5)
