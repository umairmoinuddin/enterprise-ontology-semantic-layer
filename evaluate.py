"""Build a deterministic comparison from validated, synthetic fixtures."""

import json
from pathlib import Path
from contextlib import closing

from agent_tool import categories, invoke, revision
from revenue_scope import R, ROOT, catalog, report
from semantic import Context, fixture

BASE = Path(__file__).parent
# Hand-calculated expected net amounts in USD. None means no matching orders.
GOLD = {
    "atlas": dict(headset=130, portable=130, speaker=90, setup=70,
                  audio=220, service=70, equipment=220),
    "cedar": dict(headset=500, portable=500, speaker=None, setup=600,
                  audio=500, service=600, equipment=500),
}


def compare():
    graph = catalog()
    edges = sorted((str(a)[len(R):], str(b)[len(R):])
                   for a, b in graph.subject_objects(R.directParent))
    assignments = json.loads((ROOT / "assignments.json").read_text())
    baseline = (BASE / "baseline.sql").read_text()
    cases = []
    with closing(fixture()) as db:
        for tenant, gold in GOLD.items():
            if sorted(gold) != categories():
                raise ValueError("Update independent labels for changed categories")
            ctx = Context(tenant, "analyst")
            for cat, expected in gold.items():
                result = report(db, ctx, "net revenue", cat)
                tool = invoke(db, ctx, {"metric": "net revenue", "category": cat})
                naive, count, distinct = db.execute(baseline, {
                    "edges": json.dumps(edges),
                    "assignments": json.dumps(assignments[tenant]),
                    "tenant": tenant, "category": cat,
                }).fetchone()
                if not (expected == distinct == tool["value"] == result["rows"][0][0]
                        and tool["proof_count"] == count):
                    raise ValueError(f"Disagreement for {tenant} {cat}")
                cases.append(dict(tenant=tenant, category=cat, expected=expected,
                                  path_sum=naive, sql_distinct=distinct,
                                  value=tool["value"], paths=result["paths"]))
    return {"ontology_sha256": revision(), "cases": cases,
            "overcounts": sum(c["path_sum"] != c["expected"] for c in cases)}


if __name__ == "__main__":
    print(json.dumps(compare(), indent=2))
