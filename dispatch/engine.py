"""Fold trusted source revisions into a site-scoped dispatch decision."""

import hashlib
import json
import sqlite3
import sys
from contextlib import closing
from pathlib import Path
from typing import Literal, Annotated

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter
from rdflib import Graph, Namespace, RDFS

ROOT = Path(__file__).resolve().parent
OPS = Namespace("urn:dispatch:")
SCHEMA_BYTES = (ROOT / "lineage.ttl").read_bytes()
SCHEMA = Graph().parse(data=SCHEMA_BYTES, format="turtle")
SQL = (ROOT / "exposure.sql").read_text()
ID = Annotated[str, Field(pattern=r"^[A-Z][A-Z0-9]{0,31}$")]


class Event(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", frozen=True)
    site: Literal["west", "east"]
    key: ID
    revision: int = Field(gt=0)
    at: str = Field(pattern=r"^([01][0-9]|2[0-3]):[0-5][0-9]$")


class Install(Event):
    source: Literal["MES"]
    lot: ID
    rack: ID


class Order(Event):
    source: Literal["ERP"]
    rack: ID
    shipment: ID
    usd: int = Field(gt=0, le=10**12)


class Scan(Event):
    source: Literal["WMS"]
    state: Literal["staged", "departed", "held"]


class Alert(Event):
    source: Literal["QA"]
    state: Literal["flagged"]


parse = TypeAdapter(
    Annotated[Install | Order | Scan | Alert, Field(discriminator="source")]
).validate_json


def edge(graph, relation, left, right):
    # The RDF vocabulary supplies distinct identifier spaces for each entity type.
    def node(kind, key):
        return OPS[str(SCHEMA.value(relation, kind)).split(":")[-1] + "/" + key]

    graph.add((node(RDFS.domain, left), relation, node(RDFS.range, right)))


def lineage(rows, lot):
    graph = Graph()
    for e in rows.values():
        if isinstance(e, Install):
            edge(graph, OPS.installedIn, e.lot, e.key)
            edge(graph, OPS.mountedIn, e.key, e.rack)
        elif isinstance(e, Order):
            edge(graph, OPS.fulfills, e.rack, e.key)
            edge(graph, OPS.shipsOn, e.key, e.shipment)

    def follow(node, relations, trail):
        if not relations:
            yield trail
            return
        children = sorted(graph.objects(node, relations[0]))
        if not children or (len(trail) > 1 and len(children) != 1):
            raise ValueError("Incomplete or ambiguous lineage")
        for child in children:
            yield from follow(child, relations[1:], trail + [str(child).split("/")[-1]])

    return list(
        follow(
            OPS["Lot/" + lot],
            [OPS.installedIn, OPS.mountedIn, OPS.fulfills, OPS.shipsOn],
            [lot],
        )
    )


class Stream:
    def __init__(self, site="west", lot="Q17"):
        if site not in ("west", "east"):
            raise PermissionError("Unknown site")
        self.site, self.lot = site, lot
        self.rows = {}
        self.conflicts = set()

    def apply(self, event):
        if event.site != self.site:
            return "out of scope"
        key = (event.source, event.key)
        prior = self.rows.get(key)
        if prior and event.revision < prior.revision:
            return "late"
        if prior and event.revision == prior.revision:
            if prior == event:
                return "duplicate"
            self.conflicts.add(key)
            return "conflict"
        self.conflicts.discard(key)
        self.rows[key] = event
        return "updated"

    def paths(self):
        return lineage(self.rows, self.lot)

    def encoded(self, key):
        return self.rows[key].model_dump_json().encode()

    def decision(self):
        if self.conflicts:
            return {"status": "review", "reason": "conflicting revisions"}
        if ("QA", self.lot) not in self.rows:
            return {"status": "waiting"}
        try:
            paths = self.paths()
            facts = [
                (line, ship, self.rows["WMS", ship].state, self.rows["ERP", line].usd)
                for _, _, _, line, ship in paths
            ]
        except (ValueError, KeyError):
            return {"status": "review", "reason": "missing or ambiguous evidence"}
        with closing(sqlite3.connect(":memory:")) as db:
            db.execute(
                "CREATE TABLE proofs(line TEXT, shipment TEXT, state TEXT, usd INTEGER)"
            )
            db.executemany("INSERT INTO proofs VALUES (?,?,?,?)", facts)
            groups = list(db.execute(SQL))
        fingerprint = hashlib.sha256(
            SCHEMA_BYTES + SQL.encode() + self.site.encode() + b"/" + self.lot.encode()
        )
        for key in sorted(self.rows):
            fingerprint.update(self.encoded(key))
        return dict(
            status="advisory",
            site=self.site,
            lot=self.lot,
            snapshot=fingerprint.hexdigest(),
            paths=paths,
            shipments=[
                dict(id=s, state=state, usd=usd, lines=n) for s, state, usd, n in groups
            ],
            exposure_usd=sum(g[2] for g in groups),
            staged_usd=sum(g[2] for g in groups if g[1] == "staged"),
            naive_usd=sum(f[3] for f in facts),
        )


def read(path=ROOT / "events.jsonl", site="west", lot="Q17"):
    stream = Stream(site, lot)
    with open(path) as src:
        for line in src:
            stream.apply(parse(line))
    return stream.decision()


if __name__ == "__main__":
    stream = Stream()
    for line in sys.stdin:
        try:
            change = stream.apply(parse(line))
        except ValueError:
            print(json.dumps(dict(status="review", reason="invalid input")), flush=True)
            sys.exit(1)
        if change != "out of scope":
            print(json.dumps(dict(change=change, **stream.decision())), flush=True)
