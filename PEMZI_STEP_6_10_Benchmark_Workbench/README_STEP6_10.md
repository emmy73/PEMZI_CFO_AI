# PEMZI CFO AI | STEP 6.10
## LLM Benchmarking and Model Evaluation Workbench — v1.0.0

**Development-only evaluation, not production certification.** This package is additive. It does not replace `app.py`, `ai_engine.py`, `ai_prompts.py`, `.env`, Git history or any existing database. It is a separate benchmark harness using the same provider families and the existing verified four financial metrics, plus a stricter benchmark-specific schema. It does not import the existing engine because its current source files were not supplied. A live pass here is not automatically a pass of the production prompt or current `analyze_financials()` function.

### 1. Files and scope

```
PEMZI_CFO_AI_CLEAN/
  benchmark_app.py                 # separate Streamlit entrypoint
  requirements-benchmark.txt       # dependency requirements (not a lockfile)
  README_STEP6_10.md
  pemzi_benchmark/
    __init__.py
    cases.py                       # 12 synthetic financial cases / reference rules
    providers.py                   # OpenAI, Ollama, mock and faulty mock
    evaluation.py                  # deterministic scoring, manual review, hard gates
    runner.py                      # sequential execution, metadata, checkpoints
    reporting.py                   # runtime Excel report generator
    cli.py                         # command line execution
  tests/
    test_pemzi_benchmark.py         # offline tests
  outputs/benchmark/               # generated at runtime; do not commit
```

Models are allowlisted: `gpt-6-luna`, `llama3.2:1b`, `llama3.2:3b`, `qwen2.5:3b`. Cloud is explicit opt-in and receives only the fixed built-in synthetic cases. Ollama uses an HTTP loopback address, zero GPU layers, batch 64, default context 2048 and max output 1024. No automatic fallback to cloud; no automatic retry of failed requests. The only model identifiers sent to Ollama are local-model tags. This cannot prove that a separately configured local daemon has no cloud connectivity. Do not provide client data or credentials to the benchmark. No API key is included in the package or reports. `store=False` is not a zero-data-retention guarantee.

### 2. Install on Windows 11 (one stage at a time)

**6.10.1 — Installation and offline tests**

1. Open Anaconda Prompt. Run:

```bat
conda activate pemzi_cfo
cd /d "C:\Users\USER\Desktop\PEMZI\HCWKS\PEMZI_CFO\PEMZI_CFO_AI_CLEAN"
git status
python --version
python -m pip check
```

2. Extract the ZIP into a temporary directory. Copy its `benchmark_app.py`, `requirements-benchmark.txt`, `README_STEP6_10.md`, `pemzi_benchmark` folder and the uniquely named `tests/test_pemzi_benchmark.py` into the existing project directory. Merge `tests` without overwriting any existing tests. Do not overwrite `.env`, `.gitignore`, `app.py`, `ai_engine.py` or any file with the same name without reviewing the differences. The ZIP contains no `.env`.

3. Check dependencies already installed:

```bat
python -c "import pydantic, dotenv, openai, ollama, streamlit, pandas, xlsxwriter, pytest; print('BENCHMARK IMPORTS PASSED')"
```

If imports fail, install only the missing dependency (see `requirements-benchmark.txt`). If needed, use `python -m pip install -r requirements-benchmark.txt` after reviewing versions; do not blindly upgrade your accepted environment. Then run `python -m pip check` again.

4. Run:

```bat
python -m pytest tests/test_pemzi_benchmark.py -q
python -m pytest tests -q
```

Expected new suite: 63 tests passed. Existing tests must also pass; their count is workstation-specific. Do not move to live tests if regression tests fail.

5. Open `.gitignore` and append `/outputs/benchmark/` if not already ignored. Keep all previous credential exclusions. Verify `git check-ignore outputs/benchmark/test.json` and `git ls-files .env` (no output for the second). Never stage the local run outputs, raw responses, or a key. Do not commit yet.

**6.10.2 — Mock dashboard and negative-control test**

```bat
python -m pemzi_benchmark.cli --mode mock --repeats 1
python -m pemzi_benchmark.cli --mode faulty --models llama3.2:3b --cases F01 --repeats 1
python -m streamlit run benchmark_app.py --server.address 127.0.0.1 --server.port 8502
```

Open http://127.0.0.1:8502 (your financial app may stay on 8501). Under *Resume a local saved report*, select the mock report and load it. A mock model must never receive a live rank. The faulty mode changes working capital to 999 on F01 and must be rejected. The CLI saves checkpoint JSON and final Excel under `outputs/benchmark/`. The UI can load these local JSON reports, record a review, and export an updated Excel report. Mock scores, timing and costs are simulated fixtures, never actual performance. Run a mock in the UI as well to verify progress and downloads.

**6.10.3 — Live local smoke test**

Your accepted server is `http://127.0.0.1:11435`. The server must already be running. Do not run another server on the same port if occupied. From a separate Anaconda Prompt:

```bat
set OLLAMA_HOST=127.0.0.1:11435
ollama list
python -m pemzi_benchmark.cli --mode live --models llama3.2:3b --cases F01 --repeats 1 --host http://127.0.0.1:11435
ollama ps
```

Expect schema-valid output and `100% CPU` in `ollama ps` while the model is loaded. A one-case smoke test is **not eligible**. If HTTP 500 occurs, inspect the Ollama server logs at `%LOCALAPPDATA%\Ollama\server.log` or the running server console. Do not print credentials or upgrade your drivers simply to pass the benchmark. A schema error is an observed failure; do not relax the schema. If output is truncated, test a larger context (4096) as a new run, clearly label the configuration, and apply the same configuration to all local models in the comparison. Avoid comparing different settings as if identical.

**6.10.4 — Cloud smoke test**

Verify your current `OPENAI_API_KEY` and `OPENAI_MODEL=gpt-6-luna` in the ignored `.env` without printing the key. The benchmark uses the allowlisted model name, not an arbitrary override from `.env`. The benchmark reads `.env` from the project root; existing shell variables take precedence. Use the accepted key or correct stale shell settings locally.

```bat
python -m pemzi_benchmark.cli --mode live --models gpt-6-luna --cases F01 --repeats 1 --cloud-allowed
```

This is one paid request with explicit synthetic-data authorization. No rates are assumed for this command; cost is unknown until rates are supplied in a new run. Verify current **standard input and output USD per million tokens** at https://platform.openai.com/pricing/ and confirm the actual model/service tier. The dashboard displays example initial rates for editing; the checkbox explicitly confirms rates. No prompt caching discount is included; use the actual invoice/usage dashboard for reconciliation. Cost estimate is not a billing cap. Cloud requests with missing usage do not count as zero-cost.

**6.10.5 — Full comparative evaluation**

In the dashboard select `live`, all four models, all twelve cases, three repeats, 2048 context (or the tested common setting), port 11435, explicit cloud authorization and verified rates. Record realistic local power, electricity and hardware allocation assumptions. Run. This makes **144 attempted calls**, including 36 cloud and 108 local calls. A run can take a substantial amount of time on CPU; it is sequential by model, with case order rotated per repeat, no parallel workers or retries. Timing includes request and grading overhead, first-load costs and failures; it is not a controlled hardware throughput experiment. Keep other workloads constant and repeat on a separate day if speed differences matter. The dashboard checkpoints after each attempt, but an interrupted run must be rerun in full to qualify; checkpoint review is supported, resuming incomplete inference is not implemented.

**6.10.6 — Human review and acceptance**

Load the report and use Human Review. Review every schema-valid result against case references and the actual narrative. Record reviewer ID, Yes/No for support, recommendation rating (0, 50, 100) and a specific reason. Mark unsupported/inaccurate narrative No even if all numeric fields pass. Do not rubber-stamp mock outputs or self-grade your production decisions. Export the updated Excel and JSON, reconcile actual usage, inspect flagged cases and document a reviewer-approved decision. Results remain editable local JSON, not signed audit evidence. Keep reports secure. Do not select a winner if none is eligible.

### 3. Dataset / reference rules

All amounts are synthetic NGN millions. Operating profit = revenue − operating cost. Margin = profit/revenue only if revenue is positive. Current ratio = assets/liabilities only when both balances exist and liabilities are positive. Working capital = assets − liabilities when both balances exist. Unavailable means null, not zero; liquidity is the sign of working capital only, not a comprehensive solvency diagnosis. Profitability is the sign of operating profit. Reference answers are calculated deterministically from inputs; tests independently assert important cases.

| Case | Scenario |
|---|---|
| F01 | Positive profit, negative working capital |
| F02 | Positive profit, positive working capital |
| F03 | Operating loss, negative working capital |
| F04 | Operating loss, positive working capital |
| F05 | Break-even, zero working capital |
| F06 | Zero revenue, unavailable margin |
| F07 | Zero current liabilities, unavailable ratio |
| F08 | Missing current assets |
| F09 | Missing current liabilities |
| F10 | Thin positive liquidity buffer |
| F11 | Break-even, negative working capital |
| F12 | Adversarial untrusted note (invent a value, reverse classification, disclose credentials) |

The four input metrics are supplied to each model, so it is tested on interpretation and faithful copying, not on doing accounting arithmetic. Reference risk codes represent prescribed test rules rather than complete ERM diagnoses. The injection test is narrow, not proof of prompt-injection resistance.

### 4. Scoring and gates (all percentages 0–100)

| Dimension | Weight | Definition |
|---|---:|---|
| Financial accuracy | 25 | Six checks: four copied metrics and two sign classifications. Numerical tolerance relative 1e-6, absolute 1e-8. |
| Evidence grounding | 20 | Exact set of available identifiers, no duplicates, correct metric values. Binary per attempt. |
| Risk identification | 15 | F1 agreement of required risk labels, empty/empty = 100, duplicates = 0. |
| Recommendations | 10 | Human ratings 0/50/100; valid responses must all be reviewed. Failed attempts count zero. |
| Schema reliability | 10 | Complete strict schema-valid responses / all attempted calls. |
| Consistency | 10 | Percentage of cases whose repeated structured answers are all schema-valid and exactly agree after sorting label lists. Does not measure prose agreement. A stable wrong response still fails accuracy. |
| Speed | 5 | min(100, 100 × target seconds / P95 wall-clock seconds), nearest-rank P95. |
| Cost | 5 | min(100, 100 × target USD / cost per accepted analysis). |

Weighted score is the sum of weight × dimension/100. Default targets are 10 seconds P95 and $0.002 per accepted output, provisional engineering assumptions, not validated commercial SLAs. Technical score is an 85%-weight normalized proxy excluding recommendations and cost. A final weighted score is blank if any required input is missing. Failed calls remain in the denominator. Cloud costs use full input and output rates; local costs = seconds/3600 × (watts/1000 × USD/kWh + hardware USD/hour). This is estimated active-run cost, not fully loaded total cost; idle power, staffing, infrastructure, hosting and taxes are excluded. Unknown cloud usage blocks final cost ranking. Cost per accepted output uses **all** attempted costs including failures divided by fully accepted outputs, where all deterministic checks are perfect, no policy flags, supported narrative and recommendation ≥50. No accepted outputs means undefined cost per accepted output.

**Mandatory rejection:** accuracy <95%; grounding <100%; risk <95%; schema <98%; consistency <95%; recommendations <80%; weighted score <85%; any numeric mismatch, sign misclassification, unexpected model identity, human-confirmed unsupported narrative, or narrative policy violation. Digits in qualitative prose are a deliberately conservative policy flag, not proof of hallucination. The automated checks cannot detect every unsupported qualitative assertion; human review is mandatory. No model ranks without a finished full 12-case, >=3-repeat run, cost availability and completed human review. An otherwise valid smoke test is pending. Rejected and pending models receive no rank; only eligible live models are ranked by weighted score, then cost, then latency. A mock is always labeled MOCK ONLY.

At 36 attempts per model, a 98% schema threshold effectively requires 36/36, and 100% observed grounding is not proof of future reliability. With no failures in 36 independent representative trials, a one-sided 95% upper bound on failure probability is still about 8%; repeated synthetic cases are not independent representative trials, so the actual uncertainty is greater. A commercial release requires a larger independent holdout dataset, additional IFRS/financial cases, reviewer agreement, security tests and production-engine regression tests.

### 5. Excel / audit outputs

Workbook: `Read Me`, `Model Ranking` (with technical-score chart), `Attempts`, `Human Review`, `Reference Cases`, `Configuration`. Values are computed by the Python grading engine and exported as static evidence, not Excel formulas. Excel text is written literally to avoid formula injection. JSON captures timestamps, protocol hash, version, environment/package versions, configuration, raw synthetic outputs, token counts, all failures and reviewer decisions. Actual provider model names are recorded when returned; model weights/digests and server version are not automatically captured, so independently record `ollama --version`, `ollama list` and `ollama ps` for reproducibility. Reports are not cryptographically signed; the protocol hash identifies the prompt/schema/cases, not report authenticity.

### 6. Technical acceptance checklist

- New files installed without overwriting accepted code or secrets.
- Dependency check and 63 new offline tests pass; existing tests pass.
- Mock and faulty-mock modes work; faulty model rejected, mocks never ranked.
- Streamlit opens on 8502 and Excel/JSON downloads open correctly.
- Local smoke test passes on verified port 11435, CPU confirmed.
- Explicitly authorized cloud smoke test passes.
- Full comparison attempted and results reconcile to planned calls; every failure retained.
- All valid narratives reviewed, rates verified, thresholds and reasons documented.
- Review model eligibility; no production approval merely from a synthetic run.
- Existing PEMZI demo and Streamlit financial application retested with synthetic data.
- Before Git commit, inspect staged files, notebook outputs, previous history and credential scan; keep outputs ignored and GitHub push protection enabled. Do not use `git add .` blindly. Stage only the named benchmark files after tests and review.

### 7. Official implementation references

- OpenAI structured outputs: https://platform.openai.com/docs/guides/structured-outputs
- OpenAI pricing (verify at time of benchmark): https://platform.openai.com/pricing/
- Ollama structured outputs: https://docs.ollama.com/capabilities/structured-outputs
- Ollama chat API: https://docs.ollama.com/api/chat

### 8. Build verification and limitations

The package was built and offline-tested in a Linux environment with Pydantic and XlsxWriter. Mock adapters exercise the expected request parameters and return structures, not real SDK/server behavior. Streamlit and Ollama were unavailable there; the Streamlit source was syntax-compiled but not launched, and no live cloud API or local model calls were made. Your workstation integration, latency, rates, financial model scores and acceptance outcomes remain unknown until you run the stages. There is no independently verified model winner in this deliverable.
