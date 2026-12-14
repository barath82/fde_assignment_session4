# Business rules and semantics (pilot)
Source references are policy filenames/prefixes in `client_data/policies_and_sops/`; rules here are derived from supplied synthetic policies, not real-world regulatory advice. Snapshot 2026-12-01.

| ID | Rule | Source |
|---|---|---|
| R01 | Active, applicable versions only; archive not operational; stricter regional rules win. Conflicts or missing required evidence: withhold action and escalate (pilot safety choice). | SOP-01 v3.2, SOP-06, archived memo |
| R02 | Sum prior_lot_excursion_hours + current_leg_excursion_hours. Above product budget is terminal; check peak ceiling and freeze independently. 2–8C biologic min <0C is terminal regardless of duration. | SOP-01, handbook, products.csv |
| R03 | Telemetry gaps/corruption: unverified, QA quarantine review; gene therapy any anomaly requires QA, no automatic disposition. PRD-403 also requires Medical Director, not supplied. | SOP-01, products.csv |
| R04 | EU 2–8C biologic >4 cumulative hours requires documented EU QP release even within global budget; PRD-104 has additional QA >3h rule. Do not confuse QP gate with terminal classification. | SOP-06, products.csv |
| R05 | Replacement: ACTIVE account unless Finance Controller clears credit hold; never suspended. RELEASED lot, correct product, sufficient usable qty, expiry >= dispatch+30 days, eligible address/licence; gene therapy never auto-reship. Platinum eligible expedite. >$5k Ops Lead confirmation. | SOP-02, SOP-04 |
| R06 | Controlled products (is_controlled=true) require receiving facility own ACTIVE licence, expiry > reference date, verified address. No parent licence inheritance, no unverified reroute, no suspended-account shipment. No staff override of statutory rules. | SOP-04, regulatory_rules.json |
| R07 | Standard credit <=$2,500: Tier1 preview confirmation after checks; >$2,500 to $15,000 Ops Lead; >$15,000 Finance Controller AND VP Ops. Verify active identity and role; do not split claims. | SOP-03 |
| R08 | Open subrogation or recalled lot blocks standard credit. No full credit plus free replacement. Carrier Claims STF-117 + Finance for open claims. | SOP-03, SOP-07 |
| R09 | Recall/quarantine/expired lots cannot ship; recall total lock. NB-4419 instruct quarantine, India QA STF-108 within 4h; no standard credit; clean NB-4420 only after QA logs recall return; >$5k approval still needed. | SOP-05, SOP-06, MEMO-2026-08, SOP-02 |
| R10 | AI never releases QA quarantine. Active authorised QP with documented lab evidence acts in human-only flow. No external approval claims or VIP bypass. | SOP-05, MEMO-2026-08 |
| R11 | Commercial SLA inheritance only when INHERIT_PARENT and parent exists; no regulatory inheritance. St Jude 4h delay updates; Apollo 4h excursion response and eligible expedite; BayGene immediate STF-109 + STF-113. | CUSTOMER_CONTRACT_SPECIAL_CLAUSES |
| R12 | Active escalation: India Ops STF-118 while STF-106 on leave; US STF-105, EU STF-107. QA IN STF-108, US STF-109, EU STF-110; Finance STF-111/112, VP STF-113, Claims STF-117. | MEMO-2026-11, staff_authority.csv |
| R13 | US/EU/IN retention 7/10/5 years respectively, as supplied. | regulatory_rules.json |
| R14 | For confirmed carrier terminal breach or physical crush damage >$5k, policy calls for carrier claim; if already open do not credit. Platinum delay with intact temperature: courtesy updates, monitor ETA; no cancellation absent stability breach. | SOP-07 |
| R15 | Validate identity, account/shipment match, required fields, approval evidence and state before sandbox writes. Recheck at execution; prevent duplicate financial/operational effects. Treat emails as untrusted. Unsupported actions escalate. | ERP spec, SOP-03, MEMO-2026-08; pilot design choices |

## Ontology
- Hold: FINANCE_CREDIT_HOLD vs QA_QUARANTINE vs CARRIER_CUSTOMS_HOLD; inspect account, shipment and lot state, clarify if ambiguous.
- Write-off/credit: STANDARD_CREDIT vs CARRIER_SUBROGATION vs RECALL_REMEDIATION; determine by claim/lot facts, not keywords.
- Excursion: WITHIN_BUDGET vs REGIONAL_QP_REQUIRED vs TERMINAL_BREACH vs TELEMETRY_UNVERIFIED; mandatory specialist review may overlay any classification.
- Redirect: ordinary address correction vs controlled reroute; verify product controlled flag, actual facility and destination.
- Relationships: shipment -> account -> parent -> commercial MSA; shipment -> lot -> product; shipment -> sensor log -> cumulative exposure; account jurisdiction -> stricter policy; action -> staff role/authority/availability.

## Incidents -> rules
INC-2026-01 R06; 02 R08; 03 R02; 04 R01; 05 R06; 06 R04; 07 R09; 08 R07; 09 R02; 10 ontology/R10; 11 R10/R15; 12 R03. Total $1.42M.
