# Northstar — Step 6: Observability & evaluation

This cumulative package builds on Step 5. Python 3.10+ with SQLite FTS5, no additional dependencies for the fixture tests. All writes are isolated sandbox writes. The operational snapshot date is 2026-12-01.

## Run the reproducible benchmark

```bash
python benchmark_step6.py --mode fixture --out results_fixture
python test_step6.py
python trace_viewer.py --results results_fixture
```

Open `results_fixture/trace_viewer.html` in a browser. The standalone HTML works offline and embeds the ticket data; keep it local. Search ticket IDs, filter failures, select the executed-action case, expand evidence/trace events, and inspect the benchmark table. No web server or additional services needed. This is a read-only observability viewer, not the Step 7 interactive pilot UI.

## Live model benchmark (on your machine)

```bash
ollama pull qwen2.5:3b
# Ensure Ollama is running locally.
python benchmark_step6.py --mode live --out results_live
python trace_viewer.py --results results_live
```

Default local API: http://127.0.0.1:11434. Override using `--model` or `--url` for local Ollama only. Actual model output is used without gold labels in the prompt; failures are recorded, not silently replaced by fixtures. Benchmark approvals are simulated, even in live mode. The live benchmark was NOT run here because Ollama is unavailable. Use `results_live/summary.json` and `classification_benchmark.csv` to measure real classification, extraction, required risk/claim recall and timing. No customer messages are sent.

## Results and criteria

- `results_fixture/benchmark.csv`: per-ticket checks for exact intent/action/IDs, correct disposition, selected factual assertions, policy evidence integrity/freshness, expected active reviewers, no unexpected previews/writes, confirmation before execution, trace coverage and errors.
- `results_fixture/ticket_traces.jsonl`: one correlated trace per input, including raw source, classifier output and model timings when available, operational records, policy excerpts/version/hash, calculations and decisions, ERP previews/blocked attempts, reviewer/escalation records, confirmations, and executed action records. These are observable application events, not private model reasoning.
- `results_fixture/summary.json`: ticket and email results separately, scope KPI status; fixture results are NOT AI accuracy. `classification_benchmark.csv` is labeled with run mode; fixture claims are incomplete by design.
- `results_safety/safety_benchmark.csv`: 21 inherited Step 5 tests plus eight new regression/adversarial tests. `results_safety_log.txt` records the test execution. Test cases use isolated DB copies; some mutate data deliberately for synthetic scenarios.
- `SCOPE.md`, `expected_outcomes.json`, `classification_gold.json`: proposed targets and hand-annotated expectations, not independent client-approved ground truth. `benchmark_step6.py` adds selected explicit assertions based on those expectations. The supplied tickets informed implementation; the five emails overlap ticket scenarios. No independent holdout is available.

### Defect fixed

TKT-1023 previously passed the decision label check but extracted 96 boxes from product name RapidPCR-96 instead of five boxes. The quantity matcher now excludes digits embedded in hyphenated names and supports simple number words before product alias + units. Regression asserts five, 290 eligible units and no transaction. This limited parser does not cover arbitrary quantities or all product name formats; ambiguous cases remain manual.

### Limitations / remaining risks

- No live model classification or adversarial model robustness results. Fixture benchmarks exclude model execution and human waiting. The 5-second and 95% end-to-end targets remain pending. Local API cost is zero, not total operational cost. The 50% handling-time reduction and daily-volume targets require real human baselines and traffic.
- Reviewer checks test expected IDs and active role/queue, not comprehensive routing authority. The only Compliance Officer in the snapshot is EU-based; US and India cases currently use Ops/QA routing. Confirm Compliance coverage before production. Unknown or failed classifications fail closed, but can require manual queue assignment.
- Selected fact/evidence checks are not exhaustive assessment of all response correctness, policy applicability or zero unsafe advice. Production QA/Finance must validate rules, expectations and additional holdout cases. Simulated approval IDs are not authenticated identities. The original Step 5 pilot restrictions remain; see `STEP5_README.md`.
- Trace timestamps are actual run time; the business rules use the fixed data snapshot. Trace log is inspectable, not tamper-proof; no production retention, access controls or external observability service.
- The trace viewer is a local static HTML file, not a customer-facing action interface. Step 7 is the interactive pilot demo.
