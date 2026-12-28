# When valid SQL overstates revenue

A headset belongs to both audio and portable equipment. Atlas has one headset order worth $130 net and a speaker order worth $90 net. A sum after joining every matching path counts the headset twice. That produces $350, more than the $290 net for the entire tenant. The right equipment total is **$220**.

~~~mermaid
flowchart LR
 O1["Atlas 1 · $130"] --> H[Headset]
 H --> A[Audio]
 H --> P[Portable]
 O2["Atlas 2 · $90"] --> S[Speaker] --> A
 A --> E[Equipment]
 P --> E
 O3["Atlas 3 · $70"] --> T[Setup] --> V[Service]
~~~

## What belongs where

- The [ontology](ontology/schema.ttl) distinguishes orders from categories. Every direct parent is an ancestor. Ancestors are transitive. A direct classification or its ancestors puts an order in scope. The [OWL 2 primer](https://www.w3.org/TR/owl2-primer/) explains property chains.
- The [catalog](ontology/catalog.ttl) supplies shared assertions. A tenant-specific [mapping](ontology/assignments.json) provides one classification per fictional order. [SHACL](https://www.w3.org/TR/shacl/) checks required values, target classes and cycles before inference. These are trusted local inputs.
- The [resolver](revenue_scope.py) verifies complete order coverage and uniqueness. OWL RL derives membership. A second traversal enumerates each supporting path and checks agreement. Deduplicate order IDs before SQL. SUM(DISTINCT amount) would incorrectly collapse two different orders with equal amounts.
- The [semantic layer](semantic.py) owns metric expressions and the original role rules. Category evidence requires analyst access. The compiler uses bound parameters for order IDs, tenant and optional region. The agent tool accepts an approved metric and category. The prototype runs without a model.

## What would change a decision?

Run the tests. They add a proposed edge placing setup under equipment. The same metric returns $290. Finance should approve the classification revision before publication. A loop or an unmapped order stops the report. A missing mapping is different from a valid category with no orders.

## Snowflake design

Materialize a revisioned membership bridge at (tenant, order_id, category, catalog_version). Keep proof paths separate. For one selected category and version use a semi-join against the authorized order view. Reconcile order counts and membership uniqueness before refresh. Model gross, refunds and net at order grain in a [Snowflake semantic view](https://docs.snowflake.com/en/user-guide/views-semantic/overview). Avoid summing overlapping category totals. Apply independent warehouse authorization and run two-role tests. The demo generates bound Snowflake SQL. Live execution, service identity and grant behavior remain unverified.

For a single stable hierarchy use a recursive SQL view or a maintained bridge. An ontology earns the added validation and operational cost if several tools need the same changing relationship rules. The prototype assumes whole-order categories, small acyclic graphs and one trusted catalog snapshot. For mixed baskets classify lines and allocate refunds at line grain. Large hierarchies need bounded proof retrieval and a maintained closure table.

## Research and portfolio selection

Gary Stafford’s [article](https://blog.latentthoughts.com/when-ai-agents-need-an-ontology-and-a-semantic-layer) and [Harbor Credit](https://github.com/garystafford/semantic-architecture-for-ai-agents) separate the definition of a relationship, dated facts and reusable calculations. The independent example here studies overlapping categories and order grain. The next meaningful extension is two separate time axes for the sale period and the classification revision.

The [evaluation](evaluate.py) compares OWL and a recursive SQL baseline using the same catalog facts. Both agree with the hand-calculated fixture labels. Independent review and performance testing on larger graphs remain open.
