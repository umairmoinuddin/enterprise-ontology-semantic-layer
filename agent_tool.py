"""Read-only function tool. A trusted host binds the context, never the model."""

import json
import hashlib
import sys
from contextlib import closing

from rdflib import RDF

from revenue_scope import ROOT, R, catalog, resolve, scoped_query
from semantic import METRICS, Context, fixture


def categories():
    return sorted(str(n)[len(R):] for n in catalog().subjects(RDF.type, R.Category))


def definition():
    return {
        "name": "category_metric",
        "description": "Compute one approved metric. Clarify ambiguous revenue first.",
        "parameters": {
            "type": "object",
            "properties": {
                "metric": {"enum": list(METRICS), "type": "string"},
                "category": {"enum": categories(), "type": "string"},
            },
            "required": ["metric", "category"],
            "additionalProperties": False,
        },
    }


def revision():
    digest = hashlib.sha256()
    for name in ("schema.ttl", "catalog.ttl", "assignments.json", "shapes.ttl"):
        digest.update((ROOT / name).read_bytes())
    return digest.hexdigest()


def invoke(db, context, arguments):
    if context.role != "analyst" or context.tenant not in {"atlas", "cedar"}:
        return {"status": "denied"}
    if (type(arguments) is not dict or set(arguments) != {"metric", "category"}
            or any(type(v) is not str for v in arguments.values())):
        return {"status": "invalid_request"}
    metric, category = arguments["metric"], arguments["category"]
    if metric == "revenue":
        return {"status": "clarify", "choices": ["gross revenue", "net revenue"]}
    if metric not in METRICS or category not in categories():
        return {"status": "invalid_request"}
    paths = resolve(db, context, metric, category)
    sql, params = scoped_query(context, metric, paths)
    value = db.execute(sql, params).fetchone()[0]
    return {
        "status": "ok" if paths else "empty",
        "metric": metric, "category": category,
        "unit": "orders" if metric == "order count" else "USD",
        "value": value, "orders": len(paths),
        "proof_count": sum(map(len, paths.values())),
        "ontology_sha256": revision(),
    }


if __name__ == "__main__":
    if sys.argv[1:] == ["--schema"]:
        print(json.dumps(definition(), indent=2))
    else:
        # Local example only. No identity or role is read from the input.
        with closing(fixture()) as db:
            args = json.loads(sys.argv[1]) if len(sys.argv) > 1 else {
                "metric": "net revenue", "category": "equipment"}
            print(json.dumps(invoke(db, Context("atlas", "analyst"), args), indent=2))
