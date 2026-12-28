"""Launch one read-only MCP stdio process per trusted synthetic scope."""

import argparse
import json
from contextlib import closing
from pathlib import Path

from mcp.server import MCPServer
from mcp.types import ToolAnnotations
from pydantic import BaseModel, ConfigDict

from agent_tool import categories, invoke, revision
from revenue_scope import R, ROOT, catalog
from semantic import Context, fixture


class Evidence(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    category: str
    net_usd: int | None
    paths: int
    revision: str


class Metric(Evidence):
    orders: int


class Audit(Evidence):
    path_sum_usd: int | None


def build_server(ctx, category):
    if ctx.role != "analyst" or ctx.tenant not in {"atlas", "cedar"}:
        raise PermissionError("Analyst scope required")
    if category not in categories():
        raise ValueError("Unknown category")
    server = MCPServer("revenue-evidence", log_level="WARNING")
    hints = ToolAnnotations(read_only_hint=True, destructive_hint=False)
    version = revision()
    with closing(fixture()) as db:
        result = invoke(db, ctx, {"metric": "net revenue", "category": category})
        graph = catalog()
        edges = [
            (str(a)[len(R) :], str(b)[len(R) :])
            for a, b in graph.subject_objects(R.directParent)
        ]
        mapping = json.loads((ROOT / "assignments.json").read_text())[ctx.tenant]
        path_sum, count, total = db.execute(
            Path(__file__).with_name("baseline.sql").read_text(),
            dict(
                edges=json.dumps(edges),
                assignments=json.dumps(mapping),
                tenant=ctx.tenant,
                category=category,
            ),
        ).fetchone()
    if version != revision() or result["ontology_sha256"] != version:
        raise ValueError("Catalog changed during startup")
    metric = Metric(
        category=category,
        revision=version,
        net_usd=result["value"],
        orders=result["orders"],
        paths=result["proof_count"],
    )
    audit = Audit(
        category=category,
        revision=version,
        net_usd=total,
        path_sum_usd=path_sum,
        paths=count,
    )

    @server.tool(annotations=hints)
    def category_net() -> Metric:
        """Read governed net USD, order count and classification path count."""
        return metric

    @server.tool(annotations=hints)
    def reconcile_net() -> Audit:
        """Read recursive SQL net USD and the naive sum over all paths."""
        return audit

    return server


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("tenant", choices=["atlas", "cedar"])
    p.add_argument("category", choices=categories())
    args = p.parse_args()
    build_server(Context(args.tenant, "analyst"), args.category).run(transport="stdio")
