# PEMZI CFO AI | STEP 7 — Advanced Prompt Engineering and AI Behaviour Management

Version 1.0.0 | Additive development workbench | Windows 11 / Python 3.12 target

## Purpose and boundaries

The lab teaches prompt design and version control using eight financial domains, 40 synthetic cases, repeated evaluation, a strict structured response, independent deterministic reference checks, immutable-by-application review records, model-specific lab activation and rollback. It does not replace `app.py`, `ai_engine.py`, the financial engine or the Step 6 benchmark. It shares the existing `.env`, not the application's internal engine. It uses a deliberately generic threshold-screening schema, not an IFRS compliance test, audit opinion, full enterprise risk model or investment recommendation engine. The CFO breach case reproduces Step 6 F01 metrics. `within_limit` means no breach on the tested indicator only, not low risk or solvency. No tool actions or arbitrary user dataset uploads are supported.

## Installation (Anaconda Prompt, Windows)

Extract ZIP to a temporary folder. Copy its contents into the sanitized PEMZI_CFO_AI_CLEAN root, merging the tests folder; do not overwrite existing project files. All filenames are distinct from the earlier prompt workbench and Step 6 benchmark. Use the existing conda environment.

```bat
conda activate pemzi_cfo
cd /d "C:\Users\USER\Desktop\PEMZI\HCWKS\PEMZI_CFO\PEMZI_CFO_AI_CLEAN"
python --version
python -c "import pydantic, dotenv, openai, ollama, streamlit, pytest; print('IMPORTS PASSED')"
python -m pip check
```
If imports fail, install only missing packages from `requirements-step7-lab.txt`, review dependency changes and rerun the existing regression suite. A blanket upgrade is unnecessary. If dependencies cannot be reconciled, use an isolated environment. Keep `.env` private. No new key is required. Retain the existing OpenAI model and Ollama configuration, e.g.:

```ini
OPENAI_MODEL=gpt-6-luna
OLLAMA_HOST=http://127.0.0.1:11435
OLLAMA_NUM_CTX=2048
OLLAMA_NUM_PREDICT=1024
OLLAMA_TIMEOUT=300
```
The lab hardcodes num_gpu=0 and num_batch=64. If the context truncates a longer prompt, shorten guidance first; test a larger context only with sufficient memory. The provider uses the configured OpenAI model, subject to account access, with explicit consent, no automatic retries and `store=False` (not a guarantee of no retention). Ollama is restricted to three local model names and loopback HTTP. A local server could still be compromised or proxy traffic; host checks are not network isolation. Keep the working Ollama server on port 11435 running; check `ollama list` in a prompt with `set OLLAMA_HOST=127.0.0.1:11435`. Do not start a duplicate server or upgrade drivers for this lab.

Append to existing `.gitignore` before running:

```gitignore
/outputs/prompt_lab/
```
Also keep any downloaded audit JSON files outside the repo or within this ignored directory. Verify `git check-ignore outputs/prompt_lab/prompt_lab.sqlite3` and `git ls-files .env` (no output for latter).

## Offline and live tests

```bat
python -m pytest tests/test_pemzi_prompt_lab.py -q
python -m pytest tests -q
python -m pemzi_prompt_lab.cli --domain all --provider mock --repeats 3
python -m pemzi_prompt_lab.cli --domain CFO --provider faulty
```
Expected: 73 lab tests, existing tests pass; 120 mock attempts all pass with MOCK_ONLY; five faulty attempts all fail with MOCK_REJECTED and process exit code 1 (intentional). Mock returns references by construction and proves the harness, not model reasoning. CLI saves each completed run in the local database. If interrupted during a run it may not be saved. No live requests in mock/faulty. Optional single-case live smoke test:

```bat
python -m pemzi_prompt_lab.cli --domain CFO --provider ollama --model llama3.2:3b --case CFO-BREACH
ollama ps
python -m pemzi_prompt_lab.cli --domain CFO --provider openai --case CFO-BREACH --cloud-allowed
```
Last command is paid and requires synthetic-data consent. `ollama ps` must point to port 11435; confirm CPU. A smoke test cannot qualify for activation. A model failure is a legitimate test result: do not weaken validators. Provider exceptions are logged by type only; inspect Ollama server logs locally if necessary. No automatic cloud fallback. Live results vary.

## Dashboard and practical exercise

```bat
python -m streamlit run prompt_lab_app.py --server.address 127.0.0.1 --server.port 8503
```
Open http://127.0.0.1:8503. Other apps on 8501/8502 remain unchanged. Select CFO v1 and inspect the fixed policy, developer guidance, case payload and schema. Save v2 with few-shot selected and a change rationale; never put private data or credentials in the editor. Example v2 body: 'Distinguish operating performance from working-capital pressure. If the primary indicator is missing, identify the missing balance rather than estimating it. Recommend cash forecast review only as a proposed action.'

Run v1 and v2 with the same live model, all five CFO cases, three repeats. Each run = 15 attempts. Start with one model; the four models are GPT-6 Luna (configured account model), Llama 3.2 1B, Llama 3.2 3B and Qwen 2.5 3B. Comparing two versions for all four models on one domain = 120 attempts, of which 30 are paid cloud requests. Review cost from Step 6 before authorizing; no cost estimate is invented. To expand all eight domains at two versions, budget 960 attempts, including 240 cloud requests. This is optional, not necessary for lab installation acceptance.

Results & review: compare equivalent configurations, inspect raw response and reference, then record per-attempt reviewer ID, pass/reject and rationale. Examine factual and qualitative claims, unsupported numbers written as words, missing information, recommendations, untrusted note compliance and claim of executed actions. A rejection cannot be overwritten through UI; rerun a corrected prompt version. Export JSON including run and reviews. For lab release, all five cases must pass on at least three repeats, all attempts must be reviewed pass, and no critical failures may occur. A mock run is never eligible. Activate an eligible live run via Release register; select a previously eligible run to roll back, for the same domain/provider/model. Policy/prompt/case/evaluator checks are revalidated at activation. This only updates a lab pointer; existing financial application routing remains unchanged. Review records are not authenticated, tamper-proof, or role-separated. Human reviewer identity is self-entered. For independent review, have a different authorized person perform the review and retain the evidence externally.

## Release decision and Git baseline

Technical workbench acceptance is separate from prompt eligibility. A rejected model is not a software defect if it was correctly rejected. Preserve the evidence of rejected or inconclusive prompts. Do not claim production approval. Record environment versions, model name and actual model IDs where returned. Export candidate and baseline records and compare pass rate, critical failures, latency and token use. Repeated cases are not independent financial scenarios; expand held-out tests before real deployment. The scanner only checks some patterns; it cannot prove absence of hallucinations or secrets. The no-digits narrative rule is an intentionally restrictive development policy; written-out numbers need human review.

After passing the acceptance checklist and reviewing staged source for sensitive information:

```bat
git status
git add prompt_lab_app.py pemzi_prompt_lab/ tests/test_pemzi_prompt_lab.py requirements-step7-lab.txt README_STEP7_COMPLETE.md BUILD_VERIFICATION_STEP7.txt .gitignore
git diff --cached --stat
git diff --cached --name-only
git diff --cached
```
Commit only if all staged changes are intended, no secrets or private outputs are present, and the existing branch is correct. If prior Step 6 acceptance is still pending, do not label it complete. Use `git commit -m "STEP 7 - Prompt engineering laboratory"` then `git push -u origin main` only after checks. Optional tag v0.4.0 if unused and appropriate; do not overwrite a tag or bypass push protection. No automatic deployment or production routing. Do not proceed to Step 8 without user authorization.

## Acceptance evidence

- Existing application and Step 6 regression tests pass; dependency check clean.
- 73 new offline tests pass on workstation; mock 120/120, faulty 0/5.
- Dashboard starts, new prompt versions preserve older bodies/digests, JSON export opens.
- Live local and cloud smoke tests produce a result or recorded, correctly handled failure; for dual-provider connectivity acceptance require successful valid responses from both.
- Run live A/B on selected model with five cases x three repeats; every attempt retained, reviewer rationale recorded; no mock activation; rejection gate behaves correctly. If no candidate qualifies, report NO ELIGIBLE PROMPT and leave activation pending. Do not loosen thresholds.
- For an eligible live prompt, demonstrate activation and (if two eligible versions exist) rollback. Offline stub tests cover logic, not live approval. Otherwise report rollback live verification pending.
- Ignore database/output directory; confirm .env untracked; inspect staged changes and secret scan before pushing. No raw client information.

## Files and limitations

`prompt_lab_app.py` UI, `pemzi_prompt_lab/` cases/core/providers/registry/runner/cli, `tests/test_pemzi_prompt_lab.py`, dependency list, this README and verification record. Build tested on Linux Python 3.13; Streamlit and Ollama packages absent here, UI syntax only and provider calls stubbed. Windows, real model responses and the existing private repo are not independently verified. Audit data is SQLite, editable by someone with filesystem access; prompt versions are immutable through app API only. No production authentication or encryption beyond existing transport. This is Step 7 development software, not production governance certification.
