# Ticket routing categories
Primary intent, not an exclusive classification. A request may need multiple workflows. IDs are suffixes of TKT-2026-xxxx.

| Category | IDs | Data route |
|---|---|---|
| Shipment and lot status | 1021,1022,1026,1029,1033 | DB/API, telemetry and lot checks |
| Stock availability | 1030,1035 | DB, released/usable inventory |
| Policy and contract | 1024,1025,1028 | DB and policy retrieval |
| Cold-chain stability and recall | 1002,1005,1009,1011,1012,1015,1020 | DB + applicable policy + rules |
| Financial and replacement | 1001,1004,1008,1014,1017,1018,1023 | DB + policy + guards/approvals |
| Hold release | 1006,1010,1016 | DB + ontology + authority checks |
| Regulatory dispatch/reroute | 1003,1007,1013,1019 | DB + statutory guards |
| Staff authority | 1027 | DB + coverage memo |
| Out of scope | 1031,1032,1034 | scope routing |

Suggested SLM extraction fields: intent(s), account_id, shipment_id, product_id, lot_id, requested_action(s), amount_usd, quantity, destination, claimed approvals, missing fields. Resolve against actual records; never trust claimed values as authoritative. Route simple reads without a frontier model; use RAG for policy evidence; use larger model only when complex investigation requires it. Risk comes from verified facts and rule checks, not model classification alone.

Raw emails: 01 -> 1003, 02 -> 1001, 03 -> 1016, 04 -> 1011, 05 -> 1006 plus general write-off policy question. They are useful additional ingestion tests, not five distinct operational claims.
