"""Resolve scope from a trusted local category graph before applying the SQL metric."""

import json
from pathlib import Path
from rdflib import Graph, Namespace, RDF
from owlrl import DeductiveClosure, OWLRL_Semantics
from pyshacl import validate
from semantic import Context, fixture, compile_query

ROOT = Path(__file__).parent / "ontology"
R = Namespace("urn:revenue:")


def catalog():
    return Graph().parse(ROOT / "catalog.ttl", format="turtle")


def resolve(db, context, question, category, graph=None, assignments=None):
    # The existing compiler authenticates neither users nor sessions.
    compile_query(question, context)
    if context.role != "analyst":
        raise PermissionError("Category evidence requires analyst access")
    graph = catalog() if graph is None else graph
    if (
        not isinstance(category, str)
        or (R[category], RDF.type, R.Category) not in graph
    ):
        raise ValueError("Unknown category")
    if assignments is None:
        assignments = json.loads((ROOT / "assignments.json").read_text())[
            context.tenant
        ]
    ids = [
        x[0]
        for x in db.execute(
            "SELECT order_id FROM demo_orders WHERE tenant = ?", (context.tenant,)
        )
    ]
    if (
        not ids
        or len(ids) != len(set(ids))
        or set(assignments) != {str(i) for i in ids}
    ):
        raise ValueError("Order coverage or grain mismatch")
    facts = Graph() + graph
    nodes = {i: R[f"{context.tenant}/order/{i}"] for i in sorted(ids)}
    for i, node in nodes.items():
        facts.add((node, RDF.type, R.Order))
        facts.add((node, R.classifiedAs, R[assignments[str(i)]]))
    if not validate(
        facts, shacl_graph=Graph().parse(ROOT / "shapes.ttl"), advanced=False
    )[0]:
        raise ValueError("Invalid category hierarchy or classification")
    inferred = facts + Graph().parse(ROOT / "schema.ttl")
    DeductiveClosure(OWLRL_Semantics).expand(inferred)

    def paths(node):
        if node == R[category]:
            yield [category]
            return
        for parent in sorted(graph.objects(node, R.directParent)):
            for path in paths(parent):
                yield [str(node)[len(R) :]] + path

    evidence = {}
    for i, node in nodes.items():
        proof = list(paths(R[assignments[str(i)]]))
        if bool(proof) != ((node, R.inScope, R[category]) in inferred):
            raise ValueError("Inference and path evidence disagree")
        if proof:
            evidence[i] = proof
    return evidence


def scoped_query(context, question, ids, dialect="sqlite"):
    sql, args = compile_query(question, context, dialect)
    if context.role != "analyst":
        raise PermissionError("Analyst only")
    ids = tuple(sorted(set(ids)))
    marker = "?" if dialect == "sqlite" else "%s"
    predicate = "order_id IN (" + ", ".join([marker] * len(ids)) + ")" if ids else "1=0"
    # Insert the filter before the original parameters, preserving grouping and limits.
    return sql.replace(
        " WHERE tenant = ", f" WHERE {predicate} AND tenant = "
    ), ids + args


def report(db, context, question, category, **kwargs):
    evidence = resolve(db, context, question, category, **kwargs)
    sql, args = scoped_query(context, question, evidence)
    return {
        "tenant": context.tenant,
        "request": question,
        "category": category,
        "paths": evidence,
        "rows": db.execute(sql, args).fetchall(),
    }


if __name__ == "__main__":
    db = fixture()
    try:
        print(
            json.dumps(
                report(db, Context("atlas", "analyst"), "net revenue", "equipment"),
                indent=2,
            )
        )
    finally:
        db.close()
