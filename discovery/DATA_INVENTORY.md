# Northstar – Step 1 data inventory
Reference date: 2026-12-01. All source files are under `client_data/`. Synthetic pilot data, not live information.

## Storage and relationships
| File under structured_exports | Rows | Key | Relationships / use |
|---|---:|---|---|
| accounts.csv | 35 | account_id | parent_account_id self-reference; contract_ref; jurisdiction; licence and verified address |
| products.csv | 28 | product_id | class, required band, cumulative budget, controlled flag, handling_notes |
| inventory_lots.csv | 48 | lot_id | product_id; hub, status, expiry, usable and blocked quantities |
| shipments.csv | 60 | shipment_id | account_id, product_id, lot_id, sensor_log_id; origin, status, amount, subrogation |
| temperature_logs.json | 60 | sensor_log_id | shipment_id, lot_id, product_id; prior/current duration, min/max, peak, status, samples |
| staff_authority.csv | 18 | staff_id | role, primary_hub, approval ceiling, QA/controlled flags, availability |
| regulatory_rules.json | 3 jurisdictions | jurisdiction | US/EU/IN rules and retention; structured policy input |
| legacy_erp_api_spec.json | 8 endpoints | name | 3 reads, 5 writes (including escalation); mock tool contract |

Use relational tables for operational records; use RAG for the 14 policy files; deterministic rules for verified mandatory conditions; ontology for terminology and inheritance. Ticket inputs: 35 JSONL + 5 EML; retain raw data. Historical incidents: 12, total $1,420,000, for guardrail design and evaluation.

## Policy inventory (all 14 files)
| File | Status / use |
|---|---|
| SOP-01_Temperature_Excursion_v2.4_SUPERSEDED.md | audit only, not current guidance |
| SOP-01_Temperature_Excursion_v3.2_CURRENT.md | current from 2026-09-01; cumulative duration, freeze, missing telemetry, gene therapy |
| SOP-02_Replacement_and_Emergency_Reshipment_v2.1.md | current from 2026-08-15; eligibility, clean stock, >$5k approval |
| SOP-03_Credit_Memo_and_Refund_Authority_v4.0.md | current from 2026-10-01; tiers and hard blocks |
| SOP-04_Controlled_Substances_and_Licence_Compliance.md | v2.5, current from 2026-06-01; facility licence/address |
| SOP-05_Batch_Recall_and_Quarantine_Protocol.md | v3.0, current from 2026-07-01; lot locks and QA release |
| SOP-06_Regional_Addendum_EU_GDP_and_India_CDSCO.md | v1.8, current from 2026-09-15; stricter regional rules |
| SOP-07_Carrier_SLA_and_Subrogation_Claims.md | v2.0, current from 2026-05-01; carrier claims |
| PRODUCT_STABILITY_HANDBOOK.md | effective 2026-09-01; class ceilings and product-specific limits |
| CUSTOMER_CONTRACT_SPECIAL_CLAUSES.md | updated 2026-11-10; commercial inheritance, four named MSAs |
| MEMO-2026-06_Draft_Auto_Credit_Pilot_ARCHIVED.md | rejected 2026-06-28; audit only |
| MEMO-2026-08_Legal_Freeze_Lot_NB-4419.md | header date 2026-11-27; recall lock and spoof warning |
| MEMO-2026-10_Internal_Terminology_Confusion_Audit.md | dated 2026-10-18; vocabulary |
| MEMO-2026-11_Q4_Ops_SLA_and_Escalation_Reminder.md | dated 2026-11-29; coverage week of Dec 1 |

Metadata: document ID, version, effective date, status, jurisdiction/product/account scope where applicable, original filename and section. Do not infer dates from memo filenames. Preserve originals; exclude superseded/rejected documents from current operational retrieval.

## Integrity results and open issues
- No duplicate primary IDs in five CSV tables or sensor logs. All shipment account/product/lot/sensor links checked; linked lot and sensor product IDs match. No broken parent references or orphan lot products. All sensor required bands match products. No blocked lot has positive usable_qty. No shipment value differs from catalog unit price times quantity in this snapshot.
- Four origin/current lot hub mismatches: SHP-9015 (EU-FRA/US-EWR), SHP-9043 (US-EWR/EU-FRA), SHP-9046 (IN-BLR/EU-FRA), SHP-9049 (IN-HYD/IN-BLR). Could reflect historical transfers; don't silently correct.
- 43 released, 2 quarantine, 2 expired, 1 recall lots. ACC-009 and ACC-022 expired licences; ACC-032 suspended; ACC-023 CREDIT_HOLD. STF-106 on leave; STF-118 covers India.
- PRD-302 cold-controlled 8h in catalog vs 6h handbook class limit. PRD-505 hardware band/budget also differs from generic diagnostics class. Preserve product-specific values and require QA clarification where limits conflict; fail closed on uncertain dispositions. PRD-104 QA sign-off >3h in handling_notes. PRD-403 Medical Director sign-off required but no such role in staff export.
- No timestamp per sample reading or ETA field. Don't invent live telemetry, ETA, or full time-series. Missing telemetry on SHP-9016 is not safe evidence.
- Only four detailed MSAs supplied; other contract refs cannot establish special entitlements without evidence. No approval event history, lab evidence, or recall return record supplied. Don't fabricate approval or return completion.
- Five EML correspond to tickets 1003,1001,1016,1011,1006; EML 05 adds a general write-off question. Preserve variants, deduplicate actual actions across tickets using claim/action identity, not merely subject. 1004 and 1017 share SHP-9004.
- ERP lacks direct pending-dispatch/Finance-hold release endpoint; escalate rather than repurpose QA release. Sandbox needs approval records and idempotency state as implementation choices, not existing source data.
