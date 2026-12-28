"""Opt-in shadow replay with an exact reference check before each emission."""
import json
import sys
from dispatch.engine import Stream, parse
from .candidate import Candidate


def compare(events):
    reference, candidate = Stream(), Candidate()
    for line in events:
        event = parse(line)
        change = reference.apply(event)
        candidate_change = candidate.apply(event)
        if change != candidate_change or reference.decision() != candidate.decision():
            raise RuntimeError("Candidate diverged. Withhold decision.")
        if change != "out of scope":
            yield dict(change=change, **reference.decision())


if __name__ == "__main__":
    for result in compare(sys.stdin):
        print(json.dumps(result), flush=True)
