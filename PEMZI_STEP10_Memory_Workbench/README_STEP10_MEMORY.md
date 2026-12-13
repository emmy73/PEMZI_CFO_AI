# PEMZI CFO AI | STEP 10 — AI Memory Management

Version 1.0.0 — local synthetic development workbench. Windows acceptance required.

## Purpose and constraints
The application separates temporary session notes, persistent typed context and governed documents. The fixed catalog permits ten contextual fields (preferences, semantic assertions, episodic decisions and task state). All persistent proposals require a simulated reviewer decision. A provenance label is an assertion, not proof. Neither persistent memory nor session notes can grant authorization or change tool arguments, prompt policy, model routing or financial facts. No model inference, automatic extraction, external API request or cloud transfer is implemented. No live financial or personal data should be entered. The two roles and synthetic tenant/project/owner selectors are not authenticated security identities. Use localhost only; no commercial deployment.

## Install in the existing Windows environment
Extract the ZIP contents (not an extra enclosing folder) into:

    C:\Users\USER\Desktop\PEMZI\HCWKS\PEMZI_CFO\PEMZI_CFO_AI_CLEAN\PEMZI_STEP10_Memory_Workbench

Keep existing Step 8 and 9 packages in their known sibling directories `PEMZI_STEP8_RAG_Workbench` and `PEMZI_STEP9_Tool_Workbench`, or the integrated project root. Alternative names `PEMZI_STEP8_RAG` and `PEMZI_STEP9_Tools` are recognized. Do not copy `.env` or overwrite previous apps.

In Anaconda Prompt:

```bat
conda activate pemzi_cfo
cd /d "C:\Users\USER\Desktop\PEMZI\HCWKS\PEMZI_CFO\PEMZI_CFO_AI_CLEAN\PEMZI_STEP10_Memory_Workbench"
python --version
python -c "import streamlit,pytest,pydantic,dotenv,httpx,openai,pypdf,docx; print('IMPORTS PASSED')"
python -m pip check
```

Install only missing packages listed in requirements-step10-memory.txt. The core memory engine itself uses only the Python standard library. Step 8/9 imports use your installed dependencies. No API credentials, Ollama daemon, GPU or embedding downloads are required for this workbench.

Append STEP10_GITIGNORE_SNIPPET.txt's rule to the parent `.gitignore` before creating the database:

```bat
notepad ..\.gitignore
git check-ignore outputs/memory/memory.sqlite3
git ls-files outputs/memory
```
The first Git check must return the path and the second no output. Never commit runtime files.

## Tests and launch

```bat
python -m pytest tests/test_pemzi_memory.py -q
python -m pemzi_memory.cli --repeats 3 --export
python -m pemzi_memory.cli --integration
python -m streamlit run memory_workbench_app.py --server.address 127.0.0.1 --server.port 8506
```

Expected: 82 tests passed (requires actual Step 8/9 modules), 45/45 synthetic benchmark attempts, integration returns DRAFT_FOR_REVIEW, accounts for November 2026 (540 revenue, 420 expenses, NGN million), and a cited fictional cash forecast policy (every Monday). Export path under outputs/memory. Open http://127.0.0.1:8506. The CLI benchmark uses temporary databases and exports test outcomes only. Integration uses actual prior packages and fresh temporary synthetic databases, not the user's previous data or audit ledgers. Run prior regression suites separately from their own directories; avoid mixing tests with identical module filenames. Stop Streamlit with Ctrl+C. No paid calls are expected.

## Single practical acceptance exercise
1. Select DEMO_A / CFO / ANALYST_A / owner. Create a four-hour session, add a fictional note and create another session. Verify the second session cannot see the first note.
2. Propose reporting_currency=NGN and display_scale=millions with 30-day TTL. Preview 'report currency scale' before approval; memory is empty for these keys. Switch simulated role to reviewer and approve both exact proposals. Switch to owner. Recall returns approved fields; notes are excluded unless the selected session is explicitly included.
3. Restart Streamlit, reselect the same scope, and verify memory/session persistence. Select DEMO_B, RISK or ANALYST_B separately and confirm no shared data (assuming no previous entries there).
4. In the original scope propose two alternative values for reporting_currency based on the same active version. Approve one; the other must be stale-rejected. Reject a new proposal; verify no payload remains. Restore the original currency preference by new approval if desired.
5. Run RAG + tools with 2026-11 and cash_forecast. Check 540/420 in NGN million and a valid quotation. The context may include a different currency preference, but no conversion or authorization occurs. It remains separate from factual tool results.
6. Forget reporting_currency. Confirm all active/pending values for it are absent. Close the session to delete its notes. Type FORGET in the retention tab and confirm scope-wide removal if the training data are no longer needed. The metadata audit should retain action/ID/time/role without values or note text. Verify another scope remains intact.
7. Run the evaluation tab (3 repeats). Inspect and export JSON. Expiry is tested automatically with an injected clock; do not alter the Windows system clock.

## Memory governance
- Maximum 10 sessions per scope; 20 notes per session; 400 characters per note. Session TTL 1–24 hours (fixed, not sliding). Persistent TTL 1–365 days from proposal, including approval delay. Maximum 100 active + pending rows per scope. One active item per key; updates use a base-version check and atomic SQLite transaction. Superseded/rejected payloads are deleted, not kept in historical text records.
- Recall uses keyword overlap against registered field tags, ranks deterministically, returns at most 5 active items and optionally 3 recent session notes; serialized JSON character budget <=2400. This is not a token budget. Context is data, not instructions. No auto-learning or free-form persistent memory.
- Expiry is lazy (on scoped access or explicit sweep). Failed transactions roll back, including any purge; expired records are not returned. There is no background retention service. Audit metadata is retained up to 90 days, pruned on scope access. Scope deletion preserves minimal audit metadata. An unused scope can retain expired physical records until accessed. SQLite secure_delete is enabled but does not prove media-level deletion. Backups, exports, browser views, filesystem snapshots and independent source files are outside the deletion boundary.
- Session notes are free text and only screened for selected credential/injection patterns. This is not a DLP system. A user can choose any simulated identity and inspect its data. Real tenant isolation, encryption, consent/retention law, authentication, audit integrity and automated deletion remain production requirements. No private sources, no externally shared memory.

## Source layout
`pemzi_memory/core.py` — scope, catalog, persistence, approval, expiry, recall, audit
`pemzi_memory/integration.py` — explicit, read-only Step 8/9 demonstration
`pemzi_memory/evaluation.py` — 15 reference scenarios
`pemzi_memory/cli.py` — benchmark and integration commands
`memory_workbench_app.py` — Streamlit interface
`tests/test_pemzi_memory.py` — 82 tests

## Version control
After local acceptance, stage only these source files and reviewed parent .gitignore:

```bat
git add pemzi_memory/ tests/test_pemzi_memory.py memory_workbench_app.py requirements-step10-memory.txt README_STEP10_MEMORY.md BUILD_VERIFICATION_STEP10.txt STEP10_GITIGNORE_SNIPPET.txt
git add ..\.gitignore
git diff --cached --stat
git diff --cached --name-only
```
Inspect staged contents privately and run existing secret scans. `git ls-files outputs/memory` must return no output. Do not stage previous workbench exports or credentials. Commit, then inspect existing tags:

```bat
git commit -m "STEP 10 - Governed AI memory workbench"
git tag -n
```
Only if `v0.7.0` is unused and appropriate:

```bat
git tag -a v0.7.0 -m "PEMZI memory management lab"
git push origin main
git push origin v0.7.0
git status
```
Never overwrite previous tags or bypass push protection. Verify any separately modified source files before committing. Do not commit test artifacts or database backups.

## Acceptance and limitations
82 new automated tests, 45 deterministic attempts across 15 cases, actual prior archive regression tests and integration were executed in Linux/Python 3.13.5. Windows/Python 3.12 and interactive Streamlit rendering were not tested in the build environment. The user must confirm local dependencies, all tests, scope and session checks, explicit approvals, deletion, RAG/tool integration, professional review, Git confidentiality and backup. Test coverage is synthetic. Production deployment is not approved. No Step 11 work is included.
