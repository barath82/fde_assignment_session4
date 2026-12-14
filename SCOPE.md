# Northstar BioLogistics – Phase 1 Scope Document

## 1. Problem Framing & Data Findings

Northstar BioLogistics is looking for a system that helps speed up ticket resolution and reduce operational and compliance mistakes, thereby reducing costs and human effort.

Northstar operates across 4 regional hubs and 35 hospital networks and handles 400+ tickets, emails and requests daily. Around 40–50% are simple status checks, stock lookups or basic policy questions. Complex tickets involving SOPs, CRM accounts, warehouse lots, temperature logs and legal memos take around 25–50 minutes to resolve. Northstar has suffered 12 major operational and compliance incidents totalling $1.42M.

- Outdated SOPs are sometimes referred to accidentally. These documents need to be retained for audits but excluded from active use when superseded.
- Finance, QA and Support sometimes use the same terminology to mean different things.
- Information across documents and systems needs to be linked to help support staff arrive at the correct resolution.

## 2. In-Scope vs. Out-of-Scope (4-Week Pilot)

**In scope:**
- Distinguish between simple and complex tickets based on their intent and risk, and resolve eligible simple tickets faster.
- Answer cold-chain stability and policy questions with supporting evidence, escalating safety-sensitive decisions.
- Develop tools using the mock ERP/WMS API to look up records, issue credit memos, trigger reshipments, reroute packages or release holds, subject to applicable rules and human approvals.
- Maintain an audit trail of actions, supporting evidence and approvals for QA and Compliance.

**Out of scope:** Live ERP/WMS integration and autonomous execution of actions requiring human approval. Monsoon delay predictions, a native driver app and automated 2027 contract negotiations will be deferred as they are outside the immediate ticket-resolution objective.

## 3. Architecture & 80/20 Trade-Offs

- Categorise tickets into status checks, stock lookups, policy and stability questions, and ERP action requests. Use an SLM to extract information from tickets and emails into a standard format, reducing model cost.
- Use direct DB/API lookups for operational data and RAG for SOPs and policies, as original document references and applicable versions are important. An LLM Wiki is not necessary for the pilot.
- Use a lightweight ontology and relational data model to standardise terminology and link related records, rather than building a dedicated knowledge graph.
- Use a larger LLM only for complex, multi-document analysis. Use deterministic code for calculations and guardrails, and route sensitive decisions to authorised humans before execution.
- Record each step in the database for auditing.

## 4. Success Metrics & Hard Safety Gates

Evaluate all 35 supplied tickets against expected outcomes. Proposed pilot targets:
- At least 95% correct ticket resolutions or escalations and 50% reduction in routine handling time.
- Routine response latency under 5 seconds; AI cost under $0.05 per routine ticket. Track daily resolution volume, latency and cost by category.
- Zero unsafe advice, compliance violations or unauthorised ERP actions; complete audit coverage.

## 5. Open Discovery Questions & Assumptions

1. Meera: What is the current ticket volume and resolution time by category?
2. Meera: Which tickets can be resolved without human intervention?
3. QA: How do we identify the applicable SOP when documents conflict?
4. QA: Which decisions require mandatory human approval?
5. Finance: What are the approval rules and limits for credits and other financial actions?
6. IT: Which systems provide authoritative operational data and how frequently is it updated?

**Assumptions:** The pilot uses the supplied dataset and mock ERP API. Expected outcomes and KPI targets will need client validation before production.
