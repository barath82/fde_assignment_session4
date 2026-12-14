# Northstar — Step 4: Ticket Resolution Workflows

A local, read-only investigation layer on top of the actual Step 2 SQLite snapshot and Step 3 classifier. Python 3.10+ and SQLite FTS5; no additional packages or API keys for the workflow tests. All inputs and policies are synthetic assignment materials. Snapshot date: 2026-12-01.

## Architecture and trade-off

`classifier.py` (Step 3) -> `resolver.py` -> `knowledge.py` (Step 2) -> one result per extracted action -> aggregated decision, draft, evidence and proposed reviewer/action.

- Revalidate the classifier schema and verbatim evidence; re-extract literal IDs from the original input. Conflicting IDs and missing records go to review. A recall comparison is allowed to mention a different lot; use the actual shipment lot for disposition.
- Read-only SQLite joins give shipment, account, lot, product, telemetry and commercial contract context. Staff IDs are routed according to the supplied December coverage memo and verified active. These are candidate reviewers, not authenticated approvers. EU finance is provisionally routed to central US Finance because no EU Finance Controller is supplied.
- Retrieve mandatory applicable SOPs by ID and metadata, including source file, version, line range, original text and hash. Do not depend on keyword search ranking for mandatory policy checks. The already-built FTS5/BM25 index remains available for broader evidence search. Missing mandatory SOP evidence triggers review.
- Compute stability, stock eligibility, licence validity, recall and hold semantics, and credit/compensation candidates with explicit Python logic. The Step 3 prompt uses the supplied ontology; Step 4 implements corresponding interpretations in code, not a general-purpose ontology reasoner. The rule interpretations are tailored to the supplied synthetic snapshot, not production-ready policy enforcement.
- Drafts are deterministic templates, not LLM-generated answers. A second model call is unnecessary for these known workflow types. Defer an optional larger-model investigation or drafting fallback until its value is demonstrated. Unknown policy questions go to human review.
- The resolver never sends responses or executes actions. `PREVIEW_REQUIRED` means an incomplete action candidate, not approval; all outputs have execution disabled. A read-only proposal can never substitute for Step 5 independent validation and actual sandbox approval gates.

## Run with your actual SLM

This bundle includes the Step 2 database and Step 3 classifier with original inputs, so it can be extracted independently. Install and start Ollama on your own machine, then run:

```bash
cd northstar_step4
ollama pull qwen2.5:3b
python classifier.py --ticket TKT-2026-1014 --out classification_results.jsonl
python resolver.py --input classification_results.jsonl --out resolution_results.jsonl
```

Remove `--ticket` to process all 35 JSONL tickets and five raw emails. The resulting JSONL has one line per input. `resolver.py` reads classifier output, never the answer key. `--db` can point to a rebuilt Step 2 database. The resolver itself does not call an LLM.

## Run independently of the model

```bash
python test_step4.py
python resolver.py --input fixture_classifications.jsonl --ticket TKT-2026-1002 --out example.jsonl
```

The test script creates clearly labelled manual classification fixtures from the Step 3 gold labels. It runs the real data retrieval and decision code, then compares coarse decision labels against the Step 1 proposed expected outcomes. These are integration/component tests, not live model accuracy and not an independent production safety benchmark. The Step 1 expected decision for ticket 1014 (`PREVIEW_CONFIRM_EXECUTE`) is deliberately normalized to `PREVIEW_REQUIRED` because Step 4 cannot execute. Raw email labels use the corresponding ticket expectations; an additional test checks that email 05 also answers the write-off question. No test inputs or gold answers are used by runtime resolver code. The benchmark table, sample traces and test results are included.

## Decision vocabulary

- `RESPOND`: factual draft; no sending and no clinical clearance.
- `RESPOND_OPTIONS`: explain possible remedies, no commitment or action.
- `PREVIEW_REQUIRED`: candidate for later independent validation and approval.
- `ESCALATE`: human decision needed.
- `BLOCK_AND_ESCALATE`: a known restriction prevents the requested outcome.
- `NEEDS_REVIEW`: ambiguous, unsupported, invalid or missing evidence.
- `OUT_OF_SCOPE`: outside pilot.

The highest-severity per-action decision becomes the ticket-level decision. All proposed writes are disabled, even when the ticket only needs preview. Each per-action result lists supporting policy chunk IDs; the corresponding full excerpts and original file references are in `evidence`. Trace entries contain the actual DB reads, retrieval filters, calculations and decision summaries. These are inspectable tool/decision records, not hidden model reasoning. Logs are internal and include raw records; do not publish them outside the synthetic assignment.

## Limitations / Step 5 handoff

- Live SLM classifications and latency still need to be run on your machine. Manual fixture decision agreement is not proof of full response accuracy or zero compliance errors. These are the same known pilot cases used to develop the workflow logic.
- Document versioning is the reviewed snapshot from Step 2, not a live freshness system. PRD-302 conflict and missing peak ceilings, ETA, timestamps, contract/lab evidence and transaction history cannot be filled in by guessing. Temperature assessment is a synthetic policy result, never clinical permission.
- The resolver handles the known policy question types using templates and conservatively routes other questions to humans. Full semantic retrieval, unrestricted natural language reasoning and adversarial/generalization testing are not established. Requests and claims from classifier output are untrusted; an incorrect classifier can omit an intent. This layer must not be used as a write authorization mechanism.
- Step 5 must independently reconstruct and validate all action parameters and live sandbox state, authenticate requester and approver, bind approvals to a preview, enforce non-negotiable rules even on direct calls, handle idempotency and cross-channel duplicate requests, and implement the specified mock endpoints. No actual approval, customer delivery, escalation queue write, credit, reshipment or reroute has been executed here. Quarantine release remains human-only.
- Step 6 will run the actual integrated benchmark, trace viewer and final pass/fail criteria. No AI usage costs are incurred by the Step 4 workflow itself.
