# PEMZI STEP 12 — Security and Governance Workbench

Local synthetic development gateway for the actual Step 11 state machine (and its Step 8–10 integrations). Not a production security perimeter. No real client data. No paid AI calls. Existing workbenches remain unchanged and bypass this gateway if launched directly. Do not expose them or this development server to other users/networks.

## Install (Windows 11 / Anaconda Prompt)

Extract the archive directly into `C:\Users\USER\Desktop\PEMZI\HCWKS\PEMZI_CFO\PEMZI_CFO_AI_CLEAN\PEMZI_STEP12_Security_Workbench`. The sibling folders must be named `PEMZI_STEP8_RAG_Workbench`, `PEMZI_STEP9_Tool_Workbench`, `PEMZI_STEP10_Memory_Workbench` and `PEMZI_STEP11_Agent_Workbench` and contain their actual packages. Do not overwrite prior files. Activate `pemzi_cfo` and CD into Step 12.

```bat
conda activate pemzi_cfo
cd /d "C:\Users\USER\Desktop\PEMZI\HCWKS\PEMZI_CFO\PEMZI_CFO_AI_CLEAN\PEMZI_STEP12_Security_Workbench"
python -c "import argon2,cryptography,streamlit,pydantic,pytest; print('IMPORTS PASSED')"
python -m pip check
```

If argon2 or cryptography are absent, install only missing dependencies (e.g. `python -m pip install argon2-cffi cryptography`); use requirements-step12-security.txt as a checklist rather than upgrading the entire environment. Review dependencies and run regression tests. No Ollama server or API key needed for Step 12. No secrets copied into the package.

## Initialize trusted local operator

Use a directory outside Git and the runtime DB for the 32-byte key:

```bat
set "PEMZI_SECURITY_KEY_FILE=%LOCALAPPDATA%\PEMZI\security.key"
python -m pemzi_security.cli init
python -m pemzi_security.cli provision analyst_a DEMO_A CFO analyst
python -m pemzi_security.cli provision reviewer_a DEMO_A CFO reviewer
python -m pemzi_security.cli provision auditor_a DEMO_A CFO auditor
python -m pemzi_security.cli provision analyst_b DEMO_B CFO analyst
python -m pemzi_security.cli provision risk_a DEMO_A RISK analyst
python -m pemzi_security.cli provision analyst_c DEMO_A CFO analyst
```

For each account, supply a distinct strong 14–128-character password via the hidden prompt; do not put passwords into CLI args, scripts or chat. Use fictional account names only. Initialization will not overwrite an existing key; if an existing database has no key file, recover the original key instead of creating a replacement. The CLI is deliberately trusted local-operator tooling, not remote admin authentication. Protect its code, key and data with Windows ACLs; do not share the OS account. Back up the key separately, securely. No default accounts/passwords. No MFA/SSO/reset in this lab. To disable an account and revoke its token, use `python -m pemzi_security.cli disable analyst_a` (do not disable your only analyst until after the exercise).

Append the contents of STEP12_GITIGNORE_SNIPPET.txt to parent `.gitignore`. Verify:

```bat
 git check-ignore outputs/security/security.sqlite3
 git ls-files outputs/security
```

Second command must be blank. Do not commit key files, runtime records, audit anchors, report exports or credentials.

## Test and launch

```bat
python -m pytest tests/test_pemzi_security.py -q
python -m pemzi_security.cli benchmark --repeats 3 > outputs\security\benchmark_step12.json
python -c "import json; x=json.load(open('outputs/security/benchmark_step12.json')); print({k:v for k,v in x.items() if k!='results'})"
python -m streamlit run security_workbench_app.py --server.address 127.0.0.1 --server.port 8508
```

Expected: 59 tests passed; benchmark 54/54, 18 distinct cases, PASS_SYNTHETIC_SCREEN. Open http://127.0.0.1:8508. Use only localhost. If new prompt, set the PEMZI_SECURITY_KEY_FILE environment variable again. The app stores the session token in Streamlit server session state; token validity is verified on each operation. New login revokes old session for that account; logout/disable revokes token; absolute 30-minute expiry. Five bad attempts lock account for five minutes (unknown users share a bucket). No production login security certification.

## Practical acceptance exercise

1. Login as analyst_a. Submit `performance_review` for 2026-11; expected profit 120, budget profit 140, variance -20, all NGN millions. Inspect source-grounded policy and memory metadata. Submit `board_report` for 2026-11: WAITING_APPROVAL, preview only, no approved report. A duplicate submission is denied (one goal/period/scope, even for a different analyst or a rejected run). There is intentionally no replay/reset UI. Use unused goal/period combinations or another test scope for further exercises.
2. Sign out, sign in as analyst_c (same scope), analyst_b (different tenant), and risk_a (different project); the other analyst's request must not appear. Sign in as reviewer_a, inspect exact pending job/fingerprint and preview; approve explicitly. Verify COMPLETED and report hash. Another approval is blocked. Submit board_report for 2026-12 as analyst_a, then reject as reviewer_a; verify REJECTED, no approved report. Auditor can inspect scoped records, cannot submit or approve.
3. In separate trusted operator prompt with same working directory/key path, run `python -m pemzi_security.cli halt DEMO_A CFO`; new submissions and approvals must be denied. Existing operations already claimed are not cancelled. `python -m pemzi_security.cli unhalt DEMO_A CFO` restores new-operation eligibility. No external financial transactions are available.
4. Verify audit chain and retain anchor outside Git:

```bat
python -m pemzi_security.cli verify-audit --write-anchor "%LOCALAPPDATA%\PEMZI\security-anchor-01.json"
python -m pemzi_security.cli verify-audit --anchor-file "%LOCALAPPDATA%\PEMZI\security-anchor-01.json"
```

Choose a new filename for each new anchor; do not overwrite prior anchors. Store a copy independently in protected storage. A chain with a deleted tail is detectable only against an independently retained anchor covering the removed entries. Do not deliberately corrupt your working database; use the automated temporary test DB scenarios. Metadata is plaintext; HMAC does not provide non-repudiation against an operator with key access.

5. If an actual interrupted job remains RUNNING_PREVIEW or RUNNING_APPROVED, stop all workers and verify state. Only then `python -m pemzi_security.cli quarantine JOB_ID --confirm WORKERS_STOPPED`. No automatic retries, no recovery of external transactions. For test interruption use automated scenarios.
6. Run previous regression tests in each sibling directory; expected Step 8: 77, Step 9: 68, Step 10: 82, Step 11: 66. Run earlier suites too. Inspect governance/PEMZI_RISK_REGISTER.csv and PEMZI_SECURITY_POLICY.md; assign actual owners, assess risk and retain sign-offs. These documents are proposals, not compliance certificates.

## Commit

Stage only `pemzi_security/`, `tests/test_pemzi_security.py`, `security_workbench_app.py`, `requirements-step12-security.txt`, `README_STEP12_SECURITY.md`, `BUILD_VERIFICATION_STEP12.txt`, `STEP12_GITIGNORE_SNIPPET.txt`, `governance/`, and parent `.gitignore`. Inspect staged contents privately; secret scan; no runtime files or external key. Commit `STEP 12 - Authenticated security and governance gateway`. Check existing tags; if unused, tag `v0.9.0` and push main and tag. Do not overwrite prior tags or bypass push protection.

## Scope and limitations

Only the new gateway enforces authenticated access. Trusted OS users can directly use prior modules, manipulate DB/user metadata or access key; no sandbox or OS-level tenant separation. The new job payloads are encrypted using AES-GCM with HKDF-separated keys; SQLite metadata, earlier databases and temporary synthetic Step 11 scratch files are not encrypted by this gateway. Temporary scratch is normally cleaned; interrupted runs may leave files. Downloaded reports are plaintext. No full database encryption, KMS, MFA/SSO, TLS deployment, IP throttling, automatic key rotation, external log anchoring service, SIEM, automated retention, backup scheduling or production restoration. The report is a synthetic management accounts Markdown file and separate structured financial preview, not a complete Board report. Local audit log verification is not independently immutable. No user-provided documents, real accounts or prompt data accepted. No LLM calls implemented, so no claim of production egress restriction. Underlying financial tool and RAG semantics are limited to earlier labs. The 18 synthetic cases repeat three times; not independent penetration testing. Streamlit not installed in build runtime, so UI source compiled but not launched there. Windows UI and your actual repository require local acceptance. See governance policy and risk register for release blockers.
