# Northstar — Step 2: Data and Knowledge Layer

This is a runnable, local foundation for the four-week pilot. It is based on the original supplied `client_data/` snapshot of 2026-12-01, and the Step 1 discovery. No live integrations or model calls are included.

## Decisions
- SQLite for typed operational records and entity joins; original export files remain untouched. Money is converted exactly to integer cents. JSON temperature bands/samples remain JSON text; samples are not a timestamped time series.
- All 14 documents are preserved verbatim with hashes and reviewed metadata. The 2 obsolete/rejected documents are never returned by operational retrieval; the terminology memo is separately marked reference. Dates are taken from document headers, not filenames.
- Section-based chunks carry filename, version, date, line ranges and scope. Regional addendum sections, contract clauses, handbook class rows and the lot-specific legal freeze are scoped explicitly. If scope is unknown, scoped chunks are omitted rather than guessed.
- SQLite FTS5/BM25 is the initial local lexical retriever. This is the retrieval foundation for RAG, not semantic/vector search or an answer generator. Explicit document-ID retrieval is provided so a later workflow can collect all mandatory policy sources instead of trusting search ranking. The agent must check missing evidence, conflicting limits and policy applicability before answering. Add embeddings/hybrid retrieval only if measured retrieval quality warrants it.
- Lightweight JSON ontology describes vocabulary and relationships; no separate graph database. `shipment_context` performs real joins and keeps commercial inheritance separate from facility licence evidence. Ontology interpretation, complete eligibility rules, approvals and escalation are later steps.
- No safety decision is made by this layer. Staff role lookup returns active candidates, not an authorised approver; regional coverage rules still need implementation. Inventory lookup returns raw stock, not dispatch eligibility. The database is opened read-only by consumers; a separate sandbox will handle writes later.

## Run
Requires Python 3.10+ and SQLite compiled with FTS5 (standard on most Python installations). No packages, credentials or paid services are required.

Place this folder beside the original `client_data/` or specify its path explicitly:

```sh
cd northstar_step2
python build.py --data ../client_data
python test_step2.py
```

The included `northstar.db` is already built from the supplied snapshot. The build command replaces that generated file only after a successful import. It uses a manually reviewed policy catalog for this snapshot; changes to source documents require metadata/scope review before rebuilding. It is not a production freshness-monitoring mechanism.

## Example usage

```python
from knowledge import Knowledge
k = Knowledge('northstar.db')
ctx = k.shipment_context('SHP-9002')
print(ctx['cumulative_excursion_hours'])  # 4.6
print(ctx['product']['max_cumulative_excursion_hours'])  # 4.0
for evidence in k.search(document_ids=['SOP-01', 'SOP-06', 'PRODUCT_STABILITY_HANDBOOK'],
                         jurisdiction=ctx['account']['jurisdiction'],
                         product_id=ctx['product']['product_id'], limit=100):
    print(evidence['filename'], evidence['start_line'], evidence['end_line'])
k.close()
```

Other interfaces: `inventory(product_id, hub)`, `active_staff(role, hub=None)`, `search(query, ...)`. `search` supports `jurisdiction`, `contract_ref`, `product_id`, `product_class`, `lot_id`, `document_ids`, `limit`, and `include_reference`. Explicit document retrieval with a sufficient limit is preferable for mandatory rules. The caller must supply context verified from operational records, not trust email claims. Source class-level chunks may contain multiple product IDs; product-level handling notes still need evaluation.

## Open issues inherited from discovery
- PRD-302 catalog/handbook limit conflict; PRD-505 class-level inconsistency; product-specific QA requirements. Preserve evidence, do not silently reconcile. QA must clarify.
- Missing ETA, per-reading timestamps, full MSAs, lab evidence, approval and recall-return history. Do not invent facts.
- Four historical shipment origin/current lot hub mismatches preserved, not corrected.
- Snapshot staff availability is not live. Date-dependent coverage must be validated in production.

## Test coverage
11 local tests cover record counts, cumulative calculation, obsolete-policy exclusion, lexical retrieval, region and contract filtering, handbook class scoping, facility licence non-inheritance, active staff filtering, legal freeze lot scoping and read-only access. These are component checks, not the assignment's 35-ticket benchmark. No ticket processing, ERP sandbox or end-to-end safety evaluation is implemented yet.
