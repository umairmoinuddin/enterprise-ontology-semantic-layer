"""Synthetic cold projection. No network, LLM, dashboard or upstream connector."""

import argparse
import json
import time
from .engine import Stream, parse


def run(size):
    if size < 1:
        raise ValueError("Positive rack count required")
    stream = Stream()
    start = time.perf_counter()

    def add(source, key, **fields):
        stream.apply(
            parse(
                json.dumps(
                    dict(
                        site="west",
                        source=source,
                        key=key,
                        revision=1,
                        at="16:40",
                        **fields,
                    )
                )
            )
        )

    for i in range(size):
        for suffix in ("A", "B"):
            add("MES", f"P{i}{suffix}", lot="Q17", rack=f"R{i}")
        add("ERP", f"L{i}", rack=f"R{i}", shipment=f"S{i}", usd=200000)
        add("WMS", f"S{i}", state="staged" if i % 2 == 0 else "departed")
    add("QA", "Q17", state="flagged")
    loaded = time.perf_counter()
    d = stream.decision()
    end = time.perf_counter()
    if (d["exposure_usd"], d["staged_usd"], len(d["paths"])) != (
        size * 200000,
        ((size + 1) // 2) * 200000,
        size * 2,
    ):
        raise AssertionError("Incorrect exposure")
    return dict(
        events=len(stream.rows),
        proofs=len(d["paths"]),
        lines=size,
        ingest_seconds=round(loaded - start, 3),
        projection_seconds=round(end - loaded, 3),
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--racks", type=int, default=10000)
    print(json.dumps(run(p.parse_args().racks)))
