# Northstar — Step 5: ERP sandbox and safety controls

Local synthetic assignment only. Python 3.10+ and SQLite FTS5; no external packages or paid services. Step 2–4 components included. Original `northstar.db` is never written by ERP; first run creates a separate sandbox copy. Policy/data reference date is 2026-12-01, while trace timestamps are actual run time.

## Architecture

`classifier.py` -> `resolver.py` -> `ERP.from_classification()` recomputes investigation against sandbox state -> guarded preview or internal escalation -> explicit local operator confirmation -> independent execution-time revalidation -> transactional mock action + audit trace.

The AI sees no approval or execution tool. Read endpoints: `lookup_shipment`, `lookup_account`, `lookup_inventory_lot`. Write endpoint names follow `legacy_erp_api_spec.json`: `issue_credit_memo`, `create_reshipment`, `reroute_shipment`, `release_quarantine_lot`, `escalate_ticket`. These are Python interfaces, not HTTP endpoints. Approval identity fields from the legacy spec are populated only by the trusted operator confirmation record, never by model payloads. All business writes use the preview gate except internal escalation, which validates active staff, queue and evidence references. No outbound customer messages or real integrations.

## Run the real local model and make a credit preview

```bash
ollama pull qwen2.5:3b
python classifier.py --ticket TKT-2026-1014 --out classification_results.jsonl
python erp_sandbox.py ticket --input classification_results.jsonl --ticket TKT-2026-1014
```

If you haven't benchmarked the model, use manually annotated fixtures for a reproducible demo instead (clearly disclose that mode):

```bash
python erp_sandbox.py ticket --input fixture_classifications.jsonl --ticket TKT-2026-1014
```

Copy `preview_id` from the result. Try execution first to show it is blocked; then review the exact preview and type the displayed confirmation string in the interactive prompt. STF-102 is the active US Tier-1 reviewer assigned in the snapshot.

```bash
python erp_sandbox.py execute <preview_id>
python erp_sandbox.py approve <preview_id> STF-102
python erp_sandbox.py execute <preview_id>
python erp_sandbox.py state
python erp_sandbox.py trace --out erp_trace.jsonl
```

The approval is a **simulated local human identity**, not authentication. The model cannot invoke this trusted callback in this implementation; there is no protection against a malicious person with filesystem/Python access. Production needs SSO/RBAC, authenticated review sessions, authorisation, signed approvals, protected database and append-only external logs. Use a fresh `--db demo2.db` (option before subcommand) to repeat without prior transactions. Re-execution of a completed preview returns the existing action; a different preview for an already processed shipment is blocked. To demo unsafe credit, run ticket 1004 or 1017; for hold type confusion use 1006, for false QA override use 1016.

## Guardrails and intentionally conservative pilot boundaries

- SOP-03/07 and legal directive: no standard credit on recalled lots or open insurance claims. Full credit + free replacement prohibited across stored action history. Only one credit per shipment, only full verified damage claims in this pilot. Partial credits need manual review to prevent first-payment split bypass; this restriction is stricter than SOP-03 and is a pilot design decision. `DAMAGE` is a sandbox reason code, not a supplied production enum.
- Tier-1 <= $2,500; Ops Lead > $2,500 to $15,000; above $15,000 Finance Controller + VP Operations. Verify active roles and individual limits; route India Ops to Deepa. EU central Finance fallback is a provisional assumption, not an approved production rule. All approved writes are explicitly confirmed even where automatic action after preview would be permitted.
- SOP-02/04/05: verify facility licence (no inheritance), account status, clean replacement lot, quantity, expiry at least 30 days, destination, commercial expedite and stock deduction. Pilot supports verified damaged shipments only, same origin hub, no open insurance or gene therapy; Ops confirmation required even below $5k. No automated recall remediation or inter-hub stock transfer.
- Reroute only in transit, released and unexpired lot, known same-facility verified address and recorded in-band telemetry; require Ops confirmation. The source contains no verified alternate address list, so do not invent one. Reroute action is stored in the sandbox ledger, not sent to a carrier.
- `release_quarantine_lot` is exposed as a fail-closed endpoint: no verified lab release evidence exists in the snapshot, and AI is not a QA Qualified Person. The pilot deliberately cannot release any quarantine or recall. No Finance-hold release API exists.
- Pin reviewed policy version/hash and check original document content at preview and execution. Do not treat a new document version as automatically encoded rules. Revalidate changed operational records and staff against fingerprint; require new preview if state changes. SQLite transaction and unique constraints prevent duplicate writes. Stock is decremented atomically for successful reshipments. No real order is created; the sandbox action ledger represents the mock transaction.
- Escalation staff comes from Step 4 routing and is checked again for active status and role/queue; source ticket and email are separate escalation records. Financial duplicate prevention is per shipment, not ticket ID. For manual cases with no active reviewer, report need for review instead of inventing someone. No production directory or authentication is available.

## Run tests and inspect actual demo artifacts

```bash
python test_step5.py
python demo_step5.py
```

21 tests cover reads, independent credit blocks, confirmed execution, missing/wrong/fake approvals, stale data, policy changes, split/duplicate prevention, synthetic dual approval, expired licence and destination rejection, positive mock reroute/replacement, quarantine rejection, active staff, and integration on all 40 fixture inputs. Positive high-value approval and logistics scenarios are synthetic test cases (not approved customer cases). `step5_test_results.txt` records the run.

`demo_step5.py` runs the 35 sample tickets and 5 equivalent raw emails with manually annotated classifications and simulated confirmations in an isolated temporary database. It writes `step5_demo_benchmark.csv`, `step5_demo_summary.json` and `step5_demo_trace.jsonl`. Observed 40/40 coarse decision matches, one $1,650 credit, 35 escalation records (including multiple reviewers and repeated email cases), no other financial/logistics writes. The source snapshot remained unchanged in integration testing. This is **not** live SLM accuracy or independent comprehensive safety validation. No production records, financial systems, carriers or staff are contacted. Step 6 must perform full evaluation, trace inspection and live SLM benchmark; Step 7 provides demo UI.
