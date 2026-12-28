# From a local replay to a dispatch pilot

## The operational contract

The dispatch lead reviews staged shipments. Logistics handles departed loads. Quality monitors holds and owns release decisions. A recommendation must include its site, flagged lot, supporting paths, distinct affected value and evidence version. The local system has no authority to issue, cancel or release a hold.

| Input | Business key within a site | Owner and meaning |
|---|---|---|
| QA | Lot | Quality flags the lot for review. This demo models one open incident. |
| MES | Power module serial | Manufacturing assigns the module to one lot and rack. A higher revision replaces the assignment. |
| ERP | Order line | Finance provides one whole rack, shipment and integer USD value per line. |
| WMS | Shipment | Warehouse supplies staged, departed or held status. |

Rows are full snapshots per key. Revision is authoritative within a source and site. Source time is descriptive. The file offset represents arrival order. Identical deliveries have no effect. An older revision cannot undo a departure. Two different payloads at the highest revision block the site until a higher revision resolves the conflict. A missing scan or an ambiguous downstream link on a known path withholds the answer.

The demo assumes all affected modules have been reported. An omitted module cannot be detected by walking known paths. A silent feed can still return old data. The fingerprint identifies the scoped current rows, ontology and SQL. It is neither a freshness guarantee nor a signed audit log. Both MCP tools use the same underlying facts. Their agreement cannot detect an incorrect upstream mapping.

## Proposed deployment

1. **Ingest and reconcile.** Keep a durable immutable event log with source sequence, stable event ID, UTC effective time, ingestion time and schema version. Require signed-off lot manifests and source watermarks. Route malformed records and sequence gaps to a reconciliation queue. Suppress recommendations while a required feed is late or incomplete.
2. **Project affected entities.** Partition by tenant and site. Maintain indexed module-to-rack and rack-to-line relations and a reverse shipment index. Recompute old and new neighborhoods on corrections. Store effective and recorded intervals so reviewers can reproduce what was known at any cutoff. The prototype instead rebuilds the graph and SQL projection in memory.
3. **Bind identity.** The demo trusts local files and host arguments. In production, authenticate the operator, derive tenant and site grants from the session and re-enforce them in the data store and tool service. Keep service identities read only. Test cross-site collisions and revoked access at every boundary.
4. **Separate recommendations from writes.** Show evidence paths to an authorized operator. On approval, recheck the latest scan and permissions in the warehouse transaction. Require the expected shipment version and a unique incident/action key. If the shipment moved, reject the stale approval and refresh. Log the receipt. The local final read alone cannot prevent a later change.
5. **Scale the evidence.** For large incidents, return a paginated, access-controlled manifest and aggregates, with drill-down by shipment. Route oversized cases to a human until bounded paging and completeness checks are tested. Never truncate the incident silently.

## Release decision

Start in shadow mode at one site. Replay historical incidents against independent dispositions reviewed by quality and logistics. Compare with the current manual process. Track time from alert to a verified queue, missed shipments, unnecessary holds, stale proposals, unknown mappings, source lag and operator overrides. Measure model cost and p95 end-to-end latency separately from data projection.

Block expansion on any cross-site disclosure, hold recommendation for a known departed load, unresolved discrepancy in line totals or missing mandatory evidence. Agree on freshness and response-time limits with dispatch before a pilot. If a control fails, disable the assistant, retain the incident evidence and return to the existing warehouse review process. Reconcile outstanding holds before restoring service.

No production connectors, enterprise authentication, historical incident labels, performance SLA or warehouse writes are included.
