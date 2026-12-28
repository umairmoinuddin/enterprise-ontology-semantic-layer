# Enterprise Ontology & Semantic Layer for AI Agents

[![Which orders can the warehouse still hold? Already held $480K, Departed $320K, Still staged $240K. Of $1.04M affected, only $240K still needs a hold request.](story.png)](https://umairmoinuddin.github.io/enterprise-ontology-semantic-layer/)

[Replay the dispatch decision](https://umairmoinuddin.github.io/enterprise-ontology-semantic-layer/) · [Project walkthroughs](https://github.com/umairmoinuddin/umairmoinuddin/blob/main/PROJECTS.md)

**Enterprise AI architecture · MCP and connector architecture · Tool-calling evaluation**

Advance the warehouse clock and watch which orders can still be held. The browser replays synthetic events. The server and agent integration run separately.

## Eleven minutes before dispatch, a supplier flags a faulty lot

At 16:49, a server manufacturer learns that power modules from lot **Q17** may be defective. Trucks leave at 17:00. The supplier knows the lot number, the factory tracks racks, finance sees order lines and the loading dock scans shipments. The dispatch lead needs one answer.

**Which shipments can we still stop, which have left, and how much order value is affected?**

[Download the interactive replay](https://github.com/umairmoinuddin/enterprise-ontology-semantic-layer/raw/refs/heads/main/dispatch.html) and open it locally. Press **Play** or step through six updates. The replay runs offline.

[![Final dispatch queue with module paths, shipment states and distinct order values](dispatch/preview.png)](https://github.com/umairmoinuddin/enterprise-ontology-semantic-layer/raw/refs/heads/main/dispatch.html)

This is an independent engineering prototype with fictional events. It has a working streaming input, a local dashboard and a read-only OpenAI Agents SDK workflow backed by an MCP server. The operator retains control over shipment decisions.

## My engineering decisions

- **Design** — I designed a dispatch check that separates shipments the warehouse can still hold from those logistics must handle.
- **Implementation** — I implemented [shipment tracking](dispatch/engine.py) and [read-only MCP tools](dispatch/server.py) that trace a flagged lot to affected orders.
- **AI assistance** — I used AI to help build the prototype around synthetic warehouse events.
- **What failed** — In the replay, an old staging scan arrived after departure. Using arrival order would put a departed truck back in the hold queue.
- **Before production** — I’d require a fresh warehouse status check and an authorized operator’s confirmation immediately before placing any hold.

## What changed during the incident

| Evidence received | Operational decision | Still staged |
|---|---|---:|
| 16:49 · Quality flags Q17 | Request holds for S101 and S102. Two modules belong to the same $480,000 rack. | $800,000 |
| 16:50 · S102 departs | Escalate to logistics. A warehouse hold can no longer stop this truck. | $480,000 |
| Duplicate departure and older staging scan | Preserve the departure. A last-arrival rule would put S102 back in the queue. | $480,000 |
| Late factory correction effective at 16:44 | P4 belongs to Q17. Add S103 to the queue. | $720,000 |
| 16:55 · Warehouse confirms S101 is held | Monitor S101. Only S103 still needs a hold request. | **$240,000** |

Adding every path gives **$1.52 million**. Counting each affected order line once gives **$1.04 million**. Of that, $480,000 is held, $320,000 has departed and $240,000 is staged. These are synthetic order values. Actual losses and savings are unknown.

## How the system works

~~~mermaid
flowchart TD
    A[Quality alert] --> E[Validate events and select site]
    B[Factory module assignments] --> E
    C[ERP order lines] --> E
    D[Warehouse scans] --> E
    E --> F[Resolve source revisions]
    F -->|Conflicting latest revision| X[Withhold and review]
    F --> G[RDF lot to shipment paths]
    G -->|Incomplete path| X
    G --> H[SQL exposure by distinct order line]
    H --> I[Snapshot with evidence ID]
    I --> J[Local operations dashboard]
    I --> K[Read-only MCP tools]
    K --> L[OpenAI Agents SDK structured plan]
    L --> M{Evidence still current and plan exact?}
    M -->|No| X
    M -->|Yes| N[Dispatcher reviews proposed actions]
~~~

**Ontology.** The [RDF schema](dispatch/lineage.ttl) gives identifiers a type and defines which relationships connect them. The [engine](dispatch/engine.py) follows each physical path from lot to module to rack to order line to shipment. A corrected installation changes which shipments qualify without changing the financial calculation.

**Semantic layer.** [SQL](dispatch/exposure.sql) prices each affected line once, even when multiple modules point to it. Two different lines with the same price still count twice. The latest warehouse revision determines whether that value belongs in the staged queue.

**Why use an agent?** For this fixed decision, the deterministic dashboard is sufficient. The agent is a second interface for an operator using a tool-enabled assistant. Its job is to assemble a review queue from evidence. The host owns the calculations, state transitions and acceptance rules. The example uses one bounded question and a deliberately narrow tool surface.

## Run the incident

Use Python 3.12 from the repository root. The default demo needs no API key or warehouse.

~~~sh
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-agent.txt
python -m dispatch.engine < dispatch/events.jsonl
python -m dispatch.agent
python -m unittest -v
~~~

The engine accepts newline-delimited JSON on standard input and flushes a new result after each in-scope event. The [sample feed](dispatch/events.jsonl) mixes two sites and four source systems. Delivery order and source timestamps differ intentionally.

### Watch live changes locally

In one terminal, start with the first 12 deliveries and open [the local dashboard](http://127.0.0.1:38754).

~~~sh
head -n 12 dispatch/events.jsonl > demo-feed.jsonl
python -m dispatch.console --watch demo-feed.jsonl
~~~

In a second terminal in the same directory, append the remaining deliveries.

~~~sh
tail -n +13 dispatch/events.jsonl | while IFS= read -r event; do
  printf '%s\n' "$event" >> demo-feed.jsonl
  sleep 3
done
~~~

The dashboard polls the local file every second. The staged amount should fall from $800,000 to $480,000, rise to $720,000 and finish at $240,000. The dashboard reads the deterministic projection directly. The agent runs separately on demand. To rebuild the standalone replay, run `python -m dispatch.console`.

## OpenAI Agents SDK and MCP

The [runner](dispatch/agent.py) starts a [local MCP server](dispatch/server.py) over stdio for one site and lot. The host supplies the scope. Neither tool accepts model-supplied arguments.

| Tool | Evidence |
|---|---|
| `trace_lot` | Every physical path supporting the incident |
| `shipment_state` | Shipment IDs, current states, unique line values and staged totals |

The SDK output guardrail requires both tool results, compares every proposed action and amount with host rules, and rereads the feed to detect changes. The host rechecks before returning. Four turns, a 45-second deadline and a 100-path cap bound a run. Larger incidents go to review. No tool writes to a warehouse.

| Try it | Expected result |
|---|---|
| `python -m dispatch.agent` | Request a hold for S103, escalate S102 and monitor S101 |
| `python -m dispatch.agent --challenge departed` | Reject an attempt to hold a departed shipment |
| `python -m dispatch.agent --challenge duplicate` | Reject the inflated $1.52 million total |
| `python -m unittest test_dispatch.AgentCases.test_scan_during_run` | A new scan arrives after both reads. The previously correct answer is withheld. |

The two challenge commands intentionally exit with status 1. They use scripted model turns with the real SDK, guardrail and MCP subprocess. For an optional billable run, set `OPENAI_API_KEY` in your environment and run `python -m dispatch.agent --live-model MODEL_ID --feed dispatch/events.jsonl` with a model supporting tools and structured output. Use synthetic data only. Live model accuracy has not been measured.

## Autoresearch experiment · Can we skip a graph rebuild without missing a truck?

A departure changes the warehouse state of a shipment. It rarely changes which modules went into a rack. I tested whether reusing the physical paths between scans could speed up the dispatch queue **without ever changing a decision**.

I adapted [Karpathy’s autoresearch](https://github.com/karpathy/autoresearch) into a CPU experiment. The [editable candidate](research/candidate.py) competes against a fixed reference. The [evaluator](research/evaluate.py) checks every emitted decision, including evidence IDs and paths, before accepting a speedup. A mismatch disqualifies a variant even if the final totals eventually agree.

| Variant · 64 racks | Median for 78 updates | Per-update p95 | Decision |
|---|---:|---:|---|
| Rebuild the graph | 271.166 ms | 5.014 ms | Reference |
| Ignore factory corrections | — | — | Rejected at delivery 16. Missed the P4 correction. |
| Reuse row encodings | 260.074 ms | 4.841 ms | Discarded. Less than 5% faster. |
| Reuse paths until factory or order data changes | 31.648 ms | 0.415 ms | Kept |
| Reuse both paths and row encodings | 20.673 ms | 0.243 ms | Best in this run |

**Confirmation on 128 racks** · Median compute time for the 78 updates fell from **546.614 ms to 37.678 ms** on a second synthetic trace, about **14.5× faster**. This is one local Python 3.13 ARM64 experiment with a five-second budget per eligible variant. These figures exclude initial graph construction, network, agent and UI time. The deployed default remains the reference engine.

~~~sh
python -m research.evaluate --seconds 5
python -m research.replay < dispatch/events.jsonl
~~~

The first command searches four predefined variants. The second runs the candidate beside the reference and stops on disagreement. [Recorded results](research/results.json) · [Coding agent instructions and measurement limits](research/program.md) · [Regression tests](test_research.py)

## Evidence and limits

- [Dispatch tests](test_dispatch.py) check 100 deterministic shuffles of the same feed for identical **final** state. Intermediate decisions can differ. Additional tests cover missing evidence, duplicate deliveries, conflicting revisions, equal prices, site isolation and mid-run changes.
- [Local scale probe](dispatch/benchmark.py) · Run `python -m dispatch.benchmark --racks 10000`. One Python 3.13 ARM64 run generated and ingested 40,001 synthetic events in 0.093 seconds and projected 20,000 paths onto 10,000 lines in 0.551 seconds. This measures one in-memory batch. It excludes network, dashboard, model and per-event recomputation costs.
- [Production design and failure boundaries](OPERATIONS.md) · Feed completeness, access control, scaling, human approval and rollback.
- [Revenue reconciliation lab](REVENUE.md) · The original smaller example covers OWL RL inference, SHACL validation, recursive SQL and 14 synthetic comparisons. Its tests and explorer remain available.

## Design references

[GS1 EPCIS](https://ref.gs1.org/epcis/?show=classes) provides background on tracking physical events. The demo uses a compact custom schema. [OpenAI’s internal data agent](https://openai.com/index/inside-our-in-house-data-agent/) informed the emphasis on business context and scoped data access. [Anthropic’s guidance on building agents](https://www.anthropic.com/research/building-effective-agents) informed the choice to keep predictable steps in code. This example has no affiliation with either company.
