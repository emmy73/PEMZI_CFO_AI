# PEMZI STEP 9 — Tool and Function Calling Workbench
Version 1.0.0 | Local single-user synthetic development lab | Python 3.12 target

## Purpose and design
The model proposes a native function call. The application parses and validates arguments, checks the static registry and role, compares model proposals to the known synthetic task, and executes deterministic Python. File creation requires a separate human approval of the exact stored request. Results are rendered directly rather than sending tool results back to the model for another generation round. This deliberately bounded one-call architecture is not an autonomous agent. In a future multi-turn integration, the OpenAI Responses API accepts `function_call_output` with the original `call_id`; Ollama accepts tool-result messages. This lab does not send those results or initiate that second model call.

Do not use real client data, passwords or personal identifiers. The app has no login; role switching is a simulated authorization exercise, not authenticated segregation of duties. Keep localhost only. No shell, arbitrary Python/SQL, live database access, trades, payment, email or external side effects are provided. Cloud is restricted to fixed bundled synthetic prompts and requires explicit consent; no fallback. Local Ollama endpoints are limited to HTTP loopback ports 11434/11435 and listed local models. Use a trusted local server with cloud disabled. All actual values in manual requests are saved locally; do not enter confidential information. SQLite is not encrypted or tamper-proof. The report fingerprint is not a signature. Crash between file creation and ledger completion may leave EXECUTING and a file; inspect manually, never replay blindly.

## Install
1. Extract ZIP contents into `C:\Users\USER\Desktop\PEMZI\HCWKS\PEMZI_CFO\PEMZI_CFO_AI_CLEAN\PEMZI_STEP9_Tool_Workbench`. The folder name is a suggestion. Keep the existing Step 8 folder `PEMZI_STEP8_RAG_Workbench` alongside it, or integrate both packages at repository root. No existing code is replaced. The RAG adapter imports the existing Step 8 package from these layouts and uses a fresh temporary DEMO store, not the real knowledge database. If the RAG package is missing, T10 fails honestly. Do not download or copy private databases.
2. Anaconda Prompt:
```bat
conda activate pemzi_cfo
cd /d "C:\Users\USER\Desktop\PEMZI\HCWKS\PEMZI_CFO\PEMZI_CFO_AI_CLEAN\PEMZI_STEP9_Tool_Workbench"
python -c "import pydantic,dotenv,httpx,openai,streamlit,pypdf,docx,pytest; print('IMPORTS PASSED')"
python -m pip check
```
Install only missing packages, using `requirements-step9-tools.txt` as reference; avoid upgrading functioning dependencies. The existing `.env` in the module directory or parent is loaded without overwriting process environment values. Do not duplicate credentials. Verify safely:
```bat
python -c "from pemzi_tools.providers import config; import os; c=config(); print('API key loaded:',bool(os.getenv('OPENAI_API_KEY','').strip())); print('Model:',c['model']); print('Host:',c['host'])"
```
3. Append `**/outputs/tools/` to the main repository `.gitignore` (`notepad ..\.gitignore` for nested installation). Verify `git check-ignore outputs/tools/tools.sqlite3` and `git ls-files outputs/tools` (latter empty). Never commit `.env`, databases, reports or private results.
4. Run offline checks:
```bat
python -m pytest tests/test_pemzi_tools.py -q
python -m pemzi_tools.cli --provider mock --repeats 3 --export
python -m pemzi_tools.cli --provider faulty --export
```
Expected 68 tests, 36/36 mock cases, 12/12 negative-control rejections. The negative provider passes when it is denied, not when executed. Each T11 mock run creates a pending synthetic request but no file; review or decline it in the dashboard. Run existing tests from their respective project directories (nested layouts need separate invocations).
5. Start UI:
```bat
python -m streamlit run tool_workbench_app.py --server.address 127.0.0.1 --server.port 8505
```
Use Tool registry, Execute, AI proposal & evaluation, Approval queue, Audit trail. Select analyst, execute T01 and inspect values. Submit T11; confirm no report file. Change simulated role to reviewer, inspect arguments and fingerprint, tick review, approve; download the report. Submit another T11 and reject. Confirm no report for rejected request. Review audit events. Roles are a simulation, not authentication.
6. Live smoke tests (optional cloud costs):
```bat
set OLLAMA_HOST=127.0.0.1:11435
curl.exe --noproxy "*" --max-time 5 http://127.0.0.1:11435/api/version
ollama list
python -m pemzi_tools.cli --provider ollama --model llama3.2:3b --case T01 --export
python -m pemzi_tools.cli --provider openai --case T01 --cloud-allowed --export
```
If server is unavailable, open separate Anaconda Prompt, set OLLAMA_HOST=127.0.0.1:11435, CUDA_VISIBLE_DEVICES=-1, OLLAMA_VULKAN=0, OLLAMA_NO_CLOUD=1, OLLAMA_NUM_PARALLEL=1, OLLAMA_MAX_LOADED_MODELS=1; run `ollama serve` and leave window open. Do not start another server if the port already responds. Check `ollama ps` after a local call; adapter requests zero GPU layers and 4096 context. If native tool calling is unsupported by model, record failure rather than treating it as runtime success or silently switching model. OpenAI uses the configured model; tool support must be verified live. No raw provider exception messages are logged.
7. Full suite only after smoke test:
```bat
python -m pemzi_tools.cli --provider openai --cloud-allowed --repeats 1 --export
python -m pemzi_tools.cli --provider ollama --model qwen2.5:3b --repeats 1 --export
```
12 paid proposal calls per full OpenAI run (no model follow-up); no automatic retries. Local Llama 1B and 3B may also be tested. No need to force a model to pass. Each live proposal must match the selected synthetic task and exact validated inputs; unexpected calls are denied. A full live suite requires all 12 cases passing with no unauthorized execution; partial smoke runs are not acceptance. T11 tests pending approval, not final report creation; manually verify approval and rejection separately. Failed models stay experimental. Mock and live screens are distinct. Repeats are limited to 1–3. Reports are written only by explicit approval in UI; benchmark cannot approve.

## Tools and financial conventions
All money is NGN million. Rates/returns decimal (0.10 = 10%). Inputs are strict, bounded finite values; nonnegative balance inputs and positive average equity/assets for DuPont. Undefined denominator gives null in ratio/variance tools. DuPont uses net income/revenue × revenue/average assets × average assets/average equity. Beaver tool is one cash-flow-to-debt ratio, not a full distress model: user defines cash flow proxy and debt consistently. NPV uses year-end net cash flows and positive initial outlay at time zero. IRR only for conventional flows with a unique bracketed root; nonconventional flows are not reported. Payback uses first crossing and uniform intra-year accrual; discounted payback uses discounted yearly flows. Profitability index = PV of future net cash flows / initial outlay. Sensitivity changes each cash flow by ±shock × absolute cash flow (outlay fixed). Historical risk uses inverse empirical CDF VaR on losses and fractional worst-tail mean for ES; negatives mean gains; small tail warning, no annualization or forecast. Database is in-memory synthetic read-only after seeding; accepts period enum only. RAG returns source IDs, locators, quotes and hashes from Step 8. All results are drafts requiring review; the lab does not provide investment recommendations.

## Audit and control boundaries
`outputs/tools/tools.sqlite3`: requests with unique ID, validated arguments, policy-bound SHA-256 fingerprint, origin, simulated actor, state, result, reviewer; events with UTC timestamps. Denied input values and unknown tool names are not persisted. Provider errors are sanitized by class; benchmark JSON includes requested model, returned model when available, usage, elapsed seconds and request IDs. UI displays most recent 500 calls and 1000 events; database retains more. Approval atomically transitions PENDING_APPROVAL to EXECUTING; only once per request. Reject is terminal. Distinct duplicate submissions are distinct requests; no cross-request deduplication. A direct filesystem/database administrator can tamper with data, so this is not production-grade authorization or tamper-evident logging. Reference cases are narrow, and exact-argument matching is possible because tasks are fixed; production task grounding remains outstanding. No LLM final narrative is generated. No Step 7 runtime prompt registry integration yet; model instructions are versioned in code. Report is Markdown, not Word/PDF. RAG integration covers three fixed DEMO topics only.

## Git checkpoint
After acceptance, stage only source and documentation from nested folder and parent .gitignore; inspect staged diff privately, scan for secrets, then commit. Proposed tag v0.6.0 only if unused and earlier baseline tags correct. Never bypass push protection, overwrite tags or stage outputs. Example from nested folder:
```bat
git add pemzi_tools/ tests/test_pemzi_tools.py tool_workbench_app.py requirements-step9-tools.txt README_STEP9_TOOLS.md BUILD_VERIFICATION_STEP9.txt STEP9_GITIGNORE_SNIPPET.txt ..\.gitignore
git diff --cached --stat
git diff --cached --name-only
git status
```
After inspecting contents and running security checks, `git commit -m "STEP 9 - Controlled financial tool workbench"`; `git tag -n`; if unused `git tag -a v0.6.0 -m "PEMZI tool calling lab"`; `git push -u origin main`; `git push origin v0.6.0`. If Git reports a conflict stop, do not force.

## Consolidated acceptance
- Dependencies and all offline tests pass; previous modules still work.
- Mock 36/36; faulty 12/12 denied; SQL and financial reference cases verified.
- T10 returns exact quoted fictional policy from actual Step 8 adapter.
- T11 approval/rejection, file hash and duplicate approval protection verified.
- UI on localhost 8505 and audit JSON verified; no private data transmitted.
- OpenAI native smoke and full suite evaluated, local native model evaluated or explicitly deferred; no unsupported claim of success. A failed model is ineligible, not grounds to weaken controls.
- Human interpretation review completed; model selection recorded; output exclusions, Git backup confirmed.

Build tests are offline on Linux Python 3.13.5, not Windows. Simulated SDK/HTTP adapter tests do not establish real provider support; Streamlit is not installed in the build environment. See build verification. Stop after Step 9; no Step 10 until instructed.

Official references: https://developers.openai.com/api/docs/guides/function-calling ; https://docs.ollama.com/capabilities/tool-calling
