"""Fixed workload, reference implementation and acceptance gates for dispatch."""

import argparse
import json
import math
import random
import statistics
import time
import platform
import hashlib
from functools import partial
from pathlib import Path
from dispatch.engine import ROOT, Stream, parse
from .candidate import Candidate


def workloads(seed, size):
    rng = random.Random(seed)

    def event(source, key, revision=1, site="west", **fields):
        return parse(
            json.dumps(
                dict(
                    site=site,
                    source=source,
                    key=key,
                    revision=revision,
                    at="16:45",
                    **fields,
                )
            )
        )

    warm = []
    for i in range(size):
        for suffix in ("A", "B"):
            warm.append(event("MES", f"P{i}{suffix}", lot="Q17", rack=f"R{i}"))
        warm.append(
            event(
                "ERP",
                f"L{i}",
                rack=f"R{i}",
                shipment=f"S{i}",
                usd=rng.choice([200000, 320000, 480000]),
            )
        )
        warm.append(event("WMS", f"S{i}", state="staged"))
    warm.append(event("QA", "Q17", state="flagged"))
    updates = []
    for i in rng.sample(range(size), 24):
        scan = event("WMS", f"S{i}", 2, state=rng.choice(["departed", "held"]))
        updates.extend([scan, scan, event("WMS", f"S{i}", 1, state="staged")])
    updates[12:12] = [
        event("WMS", "S0", 99, site="east", state="departed"),
        event("MES", "P0A", 2, lot="Q18", rack="R0"),
        event("ERP", "L1", 2, rack="R1", shipment="S0", usd=480000),
    ]
    updates.extend(
        [
            event("WMS", "S0", 3, state="held"),
            event("WMS", "S0", 3, state="departed"),
            event("WMS", "S0", 4, state="departed"),
        ]
    )
    return warm, updates


def run(factory, work):
    stream = factory()
    warm, updates = work
    for e in warm:
        stream.apply(e)
    stream.decision()
    observations = []
    times = []
    for event in updates:
        start = time.perf_counter_ns()
        answer = (stream.apply(event), stream.decision())
        times.append((time.perf_counter_ns() - start) / 1e6)
        observations.append(answer)
    return observations, times


def verify(factory):
    events = [parse(line) for line in (ROOT / "events.jsonl").read_text().splitlines()]
    for seed in range(11):
        order = events if not seed else random.Random(seed).sample(events, len(events))
        oracle = Stream()
        candidate = factory()
        for i, e in enumerate(order):
            if (oracle.apply(e), oracle.decision()) != (
                candidate.apply(e),
                candidate.decision(),
            ):
                return f"fixture {seed}, delivery {i + 1} ({e.source} {e.key})"
    return None


def score(factory, work, oracle, seconds):
    totals = []
    tails = []
    deadline = time.monotonic() + seconds
    while not totals or time.monotonic() < deadline:
        observed, times = run(factory, work)
        if observed != oracle:
            return dict(decision="reject", reason="generated trace mismatch")
        totals.append(sum(times))
        tails.append(sorted(times)[math.ceil(len(times) * 0.95) - 1])
    return dict(
        passes=len(totals),
        median_ms=round(statistics.median(totals), 3),
        p95_ms=round(statistics.median(tails), 3),
    )


def experiment(seconds=5, size=64):
    work = workloads(17, size)
    oracle, _ = run(Stream, work)
    baseline = score(Stream, work, oracle, seconds)
    best = baseline
    champion = Stream
    records = {"reference": baseline}
    for name, make in [
        ("stale_cache", partial(Candidate, invalidate_factory=False)),
        ("row_bytes", partial(Candidate, cache_paths=False)),
        ("lineage", partial(Candidate, cache_bytes=False)),
        ("combined", Candidate),
    ]:
        problem = verify(make)
        if problem:
            result = dict(decision="reject", reason=problem)
        else:
            result = score(make, work, oracle, seconds)
            if "decision" not in result:
                if (
                    result["median_ms"] < best["median_ms"] * 0.95
                    and result["p95_ms"] <= baseline["p95_ms"]
                ):
                    result["decision"] = "keep"
                    best, champion = result, make
                else:
                    result["decision"] = "discard"
        records[name] = result
    holdout = workloads(193, size * 2)
    expected, _ = run(Stream, holdout)
    confirmation = {}
    for label, make in (("reference", Stream), ("winner", champion)):
        confirmation[label] = score(make, holdout, expected, seconds)
    ref, win = confirmation.values()
    accepted = (
        "median_ms" in win
        and win["median_ms"] < ref["median_ms"] * 0.95
        and win["p95_ms"] <= ref["p95_ms"]
    )
    return dict(
        python=platform.python_version(),
        machine=platform.machine(),
        candidate_sha256=hashlib.sha256(
            Path(__file__).with_name("candidate.py").read_bytes()
        ).hexdigest(),
        seconds_per_variant=seconds,
        racks=size,
        updates=len(work[1]),
        trials=records,
        winner=next(k for k, v in records.items() if v is best),
        confirmation_racks=size * 2,
        confirmation=confirmation,
        accepted=accepted,
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--seconds", type=int, default=5, choices=range(1, 301))
    p.add_argument("--racks", type=int, default=64, choices=[32, 64, 128])
    args = p.parse_args()
    print(json.dumps(experiment(args.seconds, args.racks), indent=2))
