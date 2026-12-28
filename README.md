# Enterprise Ontology & Semantic Layer for AI Agents

**How did an AI reporting tool get $350 in equipment sales when the entire business earned $290 in net revenue?** In this synthetic example, a headset qualifies as both audio equipment and portable equipment. A query that sums each matching path charges the same $130 order twice.

![Two classification paths for the headset and one for the speaker. Counting orders gives $220 in equipment revenue.](revenue.gif)

[Download the interactive explorer](https://raw.githubusercontent.com/umairmoinuddin/enterprise-ontology-semantic-layer/main/explorer.html) and open it locally. Select equipment, then audio. Both return $220 for Atlas. Only equipment has a duplicate path. [Inspect all 14 cases](evidence.json).

## What changed

- **Situation** — The SQL ran successfully, but the category subtotal exceeded the company total.
- **Task** — Let an agent ask for equipment revenue and explain which orders qualify.
- **Action** — I used an ontology to determine membership and a semantic layer to define net revenue. I kept every supporting path for review and passed each order ID to SQL once.
- **Result** — The headset contributes $130 and the speaker $90. The $70 setup service stays outside equipment. The figures reconcile to $290.

## How a tool call becomes an answer

```mermaid
flowchart TD
  A[Agent requests metric and category] --> B[Host checks role and binds tenant]
  B -->|Unsupported scope| X[Deny]
  B -->|Ambiguous metric| Y[Ask gross or net]
  B -->|Allowed| C[Validate order mappings and hierarchy with SHACL]
  C --> D[Infer membership with OWL RL]
  D --> E[Compare inferred membership with explicit paths]
  E --> F[Keep distinct order IDs]
  F --> G[Compute the metric with bound SQL]
  G --> H[Return aggregate, unit, counts and ontology fingerprint]
  E --> I[Local audit evidence]
```

The [tool](agent_tool.py) takes two arguments. The caller cannot supply a role, tenant, order list or SQL expression. The host supplies a trusted context. The CLI fixes that context to a fictional analyst. The [detailed report](revenue_scope.py) exposes paths for local review. The agent receives a summary.

## Run locally

Use Python 3.12. No warehouse, API key or language model is required.

```sh
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-ontology.txt
python agent_tool.py --schema
python agent_tool.py '{"metric":"net revenue","category":"equipment"}'
python revenue_scope.py
python -m unittest -v
python evaluate.py > observed.json
diff -u evidence.json observed.json
```

To integrate with an agent runtime, register the specification from `definition()` and call `invoke(db, context, arguments)` from the host. Keep the connection and identity outside model arguments. Ask for clarification on ambiguous requests. Treat denied, empty and invalid requests separately. Stop on validation errors. The demo does not authenticate callers or run a live model.

## Does this require an ontology?

A recursive SQL query can solve this example too. The [comparison](evaluate.py) checks both approaches against hand-calculated labels for two fictional tenants and seven categories each.

| Calculation | Matches expected | Equipment for Atlas |
| --- | ---: | ---: |
| Sum every matching path | 12/14 | $350 |
| [Recursive SQL](baseline.sql) with distinct orders | 14/14 | $220 |
| OWL membership with governed SQL | 14/14 | $220 |

The two overcounts occur in equipment for both tenants. These cases test the calculation, not general model accuracy. The benefit of the ontology is that multiple tools can share relationship rules, validation and evidence. For a single stable hierarchy, use the simpler SQL solution.

**Try a policy change.** The [catalog test](test_ontology.py) adds setup to equipment without changing the metric. The subtotal rises to $290. The [equal-value test](test_agent.py) shows why removing duplicate dollar amounts would discard legitimate orders.

## Deployment boundaries

[Design and Snowflake migration](DESIGN.md) · [Schema](ontology/schema.ttl) · [Quality rules](ontology/shapes.ttl) · [Background](ORIGIN.md)

This independent prototype uses synthetic, whole-order classifications and a small trusted graph. The optional [Snowflake example](snowflake_demo.py) tests tenant totals only. It requires a separately installed Snowflake connector, a named sandbox connection and warehouse compute. It creates a session temporary table and can incur charges. Live ontology execution and access enforcement in Snowflake remain unverified.
