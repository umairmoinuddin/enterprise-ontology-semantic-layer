# Enterprise Ontology & Semantic Layer for AI Agents

**How did an AI reporting tool get $350 in equipment sales when the entire business earned $290 in net revenue?** In this synthetic example, a headset qualifies as both audio equipment and portable equipment. A query that sums each matching path charges the same $130 order twice.

![Two classification paths for the headset and one for the speaker. Counting orders gives $220 in equipment revenue.](revenue.gif)

[Download the interactive explorer](https://raw.githubusercontent.com/umairmoinuddin/enterprise-ontology-semantic-layer/main/explorer.html) and open it locally. Select equipment, then audio. Both return $220 for Atlas. Only equipment has a duplicate path. [Inspect all 14 cases](evidence.json).

## OpenAI Agents SDK and MCP

**What happens if the agent picks the wrong number from a correct tool result?** The audit tool returns both $350 and $220. One explains the bug. Only the other belongs in the report.

The [OpenAI Agents SDK runner](revenue_agent.py) asks for a structured decision. The [MCP server](revenue_mcp.py) supplies two read-only tools. The host records their actual responses so a model cannot pass the check by simply claiming it verified the amount.

```mermaid
flowchart LR
  H[Host binds tenant and category] --> R[Agents SDK Runner]
  R -->|MCP over stdio| M[Scoped evidence server]
  M --> A[category_net · OWL membership]
  M --> B[reconcile_net · recursive SQL]
  A -->|2 orders · $220| G{Output guardrail}
  B -->|3 paths · $350 raw · $220 distinct| G
  R -->|Typed proposal| G
  G -->|Both reads agree with proposal| P[Release verified amount]
  G -->|Missing or conflicting evidence| X[Review without amount]
```

### Reproduce the failure

Use Python 3.12. The default run uses a [scripted model](scripted_model.py) with the real SDK, MCP subprocess, SQLite fixture and guardrail. It needs no API key.

```sh
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-agent.txt
python revenue_agent.py
```

| Replay | What the model does | What the host releases |
| --- | --- | --- |
| `python revenue_agent.py` | Reads both tools and proposes $220 | Answer with two orders and three paths |
| `python revenue_agent.py --challenge overcount` | Reads both tools and proposes $350 | Review, no amount |
| `python revenue_agent.py --challenge skip-audit` | Proposes the correct $220 after just one read | Review, no amount |

Both challenges intentionally exit with status 1. The [integration tests](test_revenue_agent.py) require the specific guardrail exception, so a broken server cannot pass a rejection test. They also cover a second tenant, reversed tool order, missing orders, repeated calls and disagreement between calculations.

### Design decisions

- **Bind scope before the run.** The host rejects unauthorized contexts and asks for clarification on “revenue” before starting MCP. Each process serves one tenant and category. Both tools take zero arguments. The CLI uses synthetic identities and provides no authentication.
- **Keep evidence outside model text.** The server prepares both results at startup from the same fixture. The client checks the tool names, validates typed results and compares category and ontology fingerprint. Both calculations share the catalog, so incorrect source mappings can affect both.
- **Bound the work.** The client permits one read per tool. The runner allows four turns and sets a 45-second deadline. Failures return a review decision. Tracing is disabled. The demo reports tool names, elapsed time and SDK token usage.
- **Keep arithmetic in SQL.** A fixed dashboard can use the query directly. The SDK demonstrates how to enforce evidence requirements when a model has discretion over which tools to call and which amount to propose.

To connect a local MCP client, use the virtual environment’s Python executable as the command and pass the absolute path to `revenue_mcp.py`, `atlas` and `equipment` as three arguments. The server uses stdio. Only the host runner enforces the final answer check.

An optional billable run uses `python revenue_agent.py equipment --live-model MODEL_ID` with an OpenAI API key in the environment and a model supporting tools and structured outputs. The model receives synthetic summaries. The scripted tests measure enforcement, and live model accuracy remains unmeasured.

## Inside the ontology calculation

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

## Verify the underlying calculations

After the setup above, run the direct function and compare the fixture results with the checked-in evidence.

```sh
python agent_tool.py --schema
python agent_tool.py '{"metric":"net revenue","category":"equipment"}'
python revenue_scope.py
python -m unittest -v
python evaluate.py > observed.json
diff -u evidence.json observed.json
```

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
