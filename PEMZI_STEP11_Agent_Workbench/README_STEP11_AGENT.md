# PEMZI STEP 11 — bounded agentic AI workbench

Version 1.0.0, single-user synthetic laboratory. No payments, trades, emails, unrestricted SQL, arbitrary code, live client databases or background scheduling. This is a controlled state machine with optional native LLM choice of one of two independent actions, not a general autonomous agent. The rules planner is the default and does not use an LLM. The model cannot decide financial values, tool arguments or approvals.

## Installation (Windows 11, Anaconda Prompt)
Extract the ZIP contents directly into `PEMZI_CFO_AI_CLEAN\PEMZI_STEP11_Agent_Workbench`. The existing Step 8, 9 and 10 workbench folders must be siblings (or their packages directly importable from the project root). Do not overwrite existing modules or copy credentials. Use the actual known sibling folder names:
- `PEMZI_STEP8_RAG_Workbench`
- `PEMZI_STEP9_Tool_Workbench`
- `PEMZI_STEP10_Memory_Workbench`

```bat
conda activate pemzi_cfo
cd /d "C:\Users\USER\Desktop\PEMZI\HCWKS\PEMZI_CFO\PEMZI_CFO_AI_CLEAN\PEMZI_STEP11_Agent_Workbench"
python --version
python -m pip check
python -c "import streamlit,pydantic,dotenv,openai,httpx,pypdf,docx,pytest; print('IMPORTS PASSED')"
python -c "from pemzi_agent.adapters import prior; prior(); import pemzi_rag,pemzi_tools,pemzi_memory; print('PRIOR MODULES FOUND')"
```
Install only missing dependencies from `requirements-step11-agent.txt`. Append the rule in `STEP11_GITIGNORE_SNIPPET.txt` to the parent `.gitignore`; verify `git check-ignore outputs/agent/agent.sqlite3` and `git ls-files outputs/agent` (latter blank). Run the following tests:

```bat
python -m pytest tests/test_pemzi_agent.py -q
python -m pemzi_agent.cli --benchmark --repeats 3 --export
python -m pemzi_agent.cli --goal performance_review --period 2026-11 --export
python -m pemzi_agent.cli --goal board_report --period 2026-11 --export
```
Expected 66 tests; 45/45 synthetic benchmark; performance COMPLETED (7 steps), report WAITING_APPROVAL (7 steps, no file). Copy the printed run ID. Inspect the exact request and verified inputs. Use the Streamlit reviewer panel, or explicitly approve/reject in CLI with the run ID substituted for RUN_ID (no quotes needed for a hex ID):

```bat
python -m pemzi_agent.cli --run-id RUN_ID --decision approve --export
python -m pemzi_agent.cli --run-id RUN_ID --export
```
Approval returns READY; continuation finalizes at step 9, checks the report file SHA-256 against the underlying Step 9 record and produces a draft. To reject instead, use `--decision reject` on a different pending request. Do not approve and reject the same request. A Step 9 report contains fictional accounts only, not the entire analysis.

```bat
python -m streamlit run agent_workbench_app.py --server.address 127.0.0.1 --server.port 8507
```
UI: create a run, execute one step or run to pause, inspect results, switch to simulated reviewer and approve or reject, switch back and continue, inspect audit and export. Memory fixture preview recalls two approved preferences and excludes a pending USD proposal; only count/authority persisted in the agent, fresh preview after completion. No real Step 10 memory is read. No automatic writes to memory.

## Negative controls and recovery
```bat
python -m pemzi_agent.cli --goal board_report --max-steps 8 --export
python -m pemzi_agent.cli --planner faulty --export
```
Expected STOPPED and DENIED respectively, nonzero CLI exits intentional. A budget below nine cannot create a pending report. A READY or WAITING_APPROVAL checkpoint can be resumed after reopening. An EXECUTING checkpoint is not automatically replayed. After confirming all workers have actually stopped, reviewer may quarantine from UI or use `python -m pemzi_agent.cli --run-id RUN_ID --quarantine --confirmation WORKERS_STOPPED --export`. Inspect the underlying run-specific Step 9 ledger and files manually; quarantine never reverses a completed file write. No retry of uncertain operations, no automatic reconciliation. The interruption tests simulate a checkpoint, not physical power loss.

## Optional live OpenAI planner
```bat
python -m pemzi_agent.cli --goal performance_review --period 2026-11 --planner openai --cloud-allowed --export
```
Explicit consent required; one paid call per normal run, only two permitted action labels are sent. No finance inputs, memory payload or user prompt sent. Parent `.env` is loaded if present; existing environment takes precedence. Endpoint is fixed to official OpenAI API. Adapter uses `OPENAI_MODEL` or the previously tested default `gpt-6-luna`. No live call was performed during build verification. Rule mode is sufficient for this deterministic task; record the live planner result or explicitly defer it. No Ollama server required. No automatic fallback after errors. Planner audit records the chosen action and mode, not provider tokens/model identity or raw responses. `store=False` is not a guarantee of zero provider retention.

## Controls and limitations
- Goals: performance_review and board_report, periods October–December 2026 only; default 9 steps, range 1–12. Review consumes one step. One native LLM decision only when both variance steps remain; all other actions forced. No open-ended reasoning, natural-language goal parsing or multi-agent system.
- Observe approved fixture memory, fetch bundled accounts via Step 9, compute both variances from returned accounts, route to Step 8 through Step 9, verify arithmetic and expected evidence, optionally request report, stop for human approval, finalize draft. Revenue shortfall takes priority over expense overrun. If neither is adverse, skip policy retrieval. Policy routing is a heuristic, not a claim that a breach occurred.
- The agent has no permissions to execute transactions. Step 9 still validates arguments and controls report creation. Simulated roles are not authenticated. SQLite transactions prevent concurrent claims/approvals of the same run under tested conditions. Separate runs can duplicate intent. Fingerprints detect selected changes, not malicious database rewriting.
- State/underlying tool writes are not one atomic transaction; uncertain outcomes are quarantined. No hard wall-clock limit for local tools, no job scheduler, no automatic retries. Reports and checkpoint data are not encrypted or tamper-proof. A report may exist even if final verification fails, so inspect the ledger.
- Existing Step 6/7 live engine and prompt activation registry are not wired in. Step 11 has its own fixed planner instruction. Actual Step 8/9/10 source packages are used; no user's private database accessed. No live LLM synthesis or full application integration. No production data, authentication, security certification, or commercial deployment.

## Version control
Stage only `pemzi_agent/`, `tests/test_pemzi_agent.py`, `agent_workbench_app.py`, `requirements-step11-agent.txt`, `README_STEP11_AGENT.md`, `BUILD_VERIFICATION_STEP11.txt`, `STEP11_GITIGNORE_SNIPPET.txt`, `..\.gitignore`. Inspect `git diff --cached --stat`, `git diff --cached --name-only`, and staged contents privately. Perform credential checks; never stage runtime outputs. After acceptance, commit `STEP 11 - Bounded agentic workflow workbench`. Inspect existing tags and use `v0.8.0` only if available and appropriate; push main and the new tag. Keep old tags unchanged.
