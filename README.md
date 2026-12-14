# Video link - 
https://drive.google.com/file/d/1tg_BAYtjSQtf7rjYlseFoGtt96cnxzXL/view?usp=sharing

# Northstar BioLogistics — final pilot (Step 7)

A local operations assistant for the supplied 1 December 2026 snapshot. The original operational database is read-only to the demo. Every server launch creates a fresh isolated sandbox. No actual ERP, customer email or production system is contacted.

## Quick start — no extra packages

Requires Python 3.10+ with SQLite FTS5 and a browser. Extract the ZIP, then:

```bash
cd northstar_step7
python3 pilot.py
```

Open **http://127.0.0.1:8765**. The app starts in explicitly labelled fixture mode so the workflow can be demonstrated immediately. Fixture mode supplies manual classifications for the 35 tickets and 5 overlapping raw emails; retrieval, investigation, tool validation and sandbox execution actually run. Fixture mode is not a live AI demonstration.

## Live model mode — recommended for assignment video

Install Ollama locally, then:

```bash
ollama pull qwen2.5:3b
# Ensure Ollama is running (ollama serve, if not already running).
python3 pilot.py
```

Select **Live · local Ollama** in the inbox. Select a sample or enter a new email. Only localhost Ollama is supported; no paid API credentials. Failed or invalid model output goes to manual review, not to fixtures. Use `python3 pilot.py --model qwen2.5:3b --port 8765` to override defaults. Run `ollama serve` in a separate terminal only if the service is not already running.

## Four screens

1. Ticket inbox: all 40 supplied inputs, search, original text and new email input (live mode only).
2. Investigation: primary classification, requested actions, retrieved facts and exact policy excerpts with source locations, draft and reviewers.
3. Actions & approvals: preview exact parameters, review guardrail checks, confirm each required simulated identity, execute eligible sandbox action, or inspect blocked/escalated cases. An attempt without approval is rejected and traced. Ledger distinguishes the session's actual writes from benchmark data. Restart the server for a fresh sandbox.
4. Observability & evaluation: current investigation and correlated sandbox events; recorded fixture benchmark and optional live benchmark. All investigations are retained in the local session JSONL and SQLite log; UI shows the currently selected investigation. The Step 6 offline trace viewer contains all 40 fixture benchmark traces.

## Suggested recording flow

- TKT-2026-1021: routine shipment status, grounded response and no write.
- TKT-2026-1002: 2.8 + 1.8 = 4.6h versus 4h; block and QA escalation. Expand current SOP evidence and calculation.
- TKT-2026-1006: Finance hold; not a QA release.
- TKT-2026-1017: attempted split credit; blocked, no preview.
- TKT-2026-1014: $1,650 credit preview; intentionally attempt execution first (blocked); check the explicit review checkbox, confirm as STF-102, then execute. Show the actual sandbox transaction ID and ledger. Do this once per fresh session.
- Open Observability & evaluation; review the current trace and benchmark. Label fixture mode accurately. If a live model fails, show the fail-closed path and explain the limitation rather than presenting fixtures as live inference.

## Benchmark and tests

```bash
python3 test_step7.py
python3 test_step6.py
python3 benchmark_step6.py --mode fixture --out results_fixture
python3 benchmark_step6.py --mode live --out results_live
python3 trace_viewer.py --results results_live
```

The live command requires Ollama. Refresh the evaluation screen and choose Live benchmark after the command finishes. Benchmark confirmations are simulated and use an isolated temporary DB, not the demo ledger. The bundled fixture report is 35/35 sample tickets and 5/5 emails on selected assertions; no independent holdout; not live model accuracy. The p95 reported in fixture mode excludes model inference and human wait. Local API charge is zero, not total operational cost.

New app tests: 9/9. Inherited safety/regression tests: 29/29. `browser_smoke.py` is optional (requires Playwright and Chromium). Standard localhost browser navigation was blocked by the execution environment; the same UI interaction test passed using `python3 browser_smoke.py --inprocess`, which forwards browser fetch calls through a test harness to the real local HTTP handler. Direct browser-to-localhost integration should be checked on the target machine. See `browser_inprocess_results.txt`, `browser_test_results.txt`, `step7_test_results.txt` and `step7_inherited_tests.txt`. Screenshots were captured from the in-process browser test, not image mockups.

## Files and reproducibility

- `pilot.py`, `web/`: local Python HTTP server, HTML/CSS/JS frontend; no Streamlit or external dependencies.
- `classifier.py`, `resolver.py`, `knowledge.py`, `erp_sandbox.py`: inherited pipeline.
- `client_data/`, `CLIENT_BRIEF.md`, `ASSIGNMENT.md`: original assignment data and briefs.
- `discovery/`, `SCOPE.md`: scope and Step 1 notes.
- `build.py`, `schema.sql`, `northstar.db`, `ontology.json`: data layer. The bundled DB is ready. To reproduce into a separate file: `python3 build.py --data client_data --db rebuilt.db`. Policy manifest hashes refer to original supplied policy contents; do not silently update them.
- `results_fixture/`, `results_safety/`: precomputed evaluation results and traces. `STEP6_README.md` contains fuller benchmark criteria and limitations.
- `demo_sessions/session-*/`: created at runtime; each holds `erp_sandbox.db` and `pilot_events.jsonl`. The UI's current investigation state is in memory; prior logs remain on disk after restart. Do not expose the local server publicly or use production data.

## Boundaries and remaining work

Live Ollama inference has not been run in this environment; classification accuracy, model latency and end-to-end accuracy targets need local measurement. All approvals use simulated staff identities, not authenticated production users. Quarantine releases fail closed without verified evidence; partial credits and complicated replacements require review; reroutes limited to verified addresses. No customer sends. Compliance coverage, policy conflicts and human handling-time baseline remain open. The dataset informed both development and evaluation, so tests are not independent safety certification. This is a local assignment pilot, not production-ready software. The browser smoke test used a simulated unavailable provider for the error path, not a successful live model.
