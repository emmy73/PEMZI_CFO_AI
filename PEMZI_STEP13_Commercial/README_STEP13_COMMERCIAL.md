# PEMZI CFO AI | Unified local pilot RC1

Version 1.0.0-rc1. Proposed Git tag v1.0.0-rc1. One browser-facing application, port 8509. **Not a production release.** Use only fictional or properly de-identified data, on a trusted local Windows workstation. Do not expose it to a network or load real confidential client records. STEP 14 is the independent test, hardening and deployment gate; STEP 15 is commercialization.

## Architecture
The FastAPI server exposes a single loopback browser interface. It reuses the original Step 12 Gateway for authenticated sessions, Argon2id passwords, RBAC, scopes, AES-GCM keys, HMAC audit chain, halt and original synthetic job execution. New encrypted asset records carry CSV accounts, policy text or two allowlisted contextual preferences. All asset operations use the same authenticated identity and audit ledger. Reviewer decisions are atomic and bound to the immutable source fingerprint; report exports are allowed only from approved accounts snapshots. No network/model calls in the web path. No old Streamlit UI, arbitrary tool, provider or SQL execution route is shipped. No external access to the user's private repository was attempted.

`vendor/manifest.json` records the original supplied archives, with SHA-256 digests. Python sources and tests from STEPS 6–12 are bundled in fixed trusted sibling directories, independent of locally modified installations. The package uses a NEW database/key; there is no migration of prior confidential databases, accounts, prompts or memory. Earlier local apps are still installed separately; stop them and do not expose their ports. The local OS operator remains trusted. The original Step 6/7 modules are used by an operator-only offline QA command; no live LLM qualification or Step 7 activation in the product. Actual Steps 8–12 are used in the original synthetic agent path. The uploaded accounts path uses the Step 9 variance function and independent Decimal reconciliation, Step 8 extractive retrieval over approved in-memory chunks, and Step 10 catalog validation for two contextual fields. It does not run the old agent against uploaded accounts or use the old memory database.

## Install (Windows Anaconda Prompt)
Extract contents directly under `C:\Users\USER\Desktop\PEMZI\HCWKS\PEMZI_CFO\PEMZI_CFO_AI_CLEAN\PEMZI_STEP13_Commercial`. Preserve the existing environment: use a new isolated environment instead of changing `pemzi_cfo`.

```bat
conda create -n pemzi_commercial python=3.12 -y
conda activate pemzi_commercial
cd /d "C:\Users\USER\Desktop\PEMZI\HCWKS\PEMZI_CFO\PEMZI_CFO_AI_CLEAN\PEMZI_STEP13_Commercial"
python -m pip install -r requirements-step13.txt
python -m pip check
python -m pytest tests/test_commercial.py -q
python -m pemzi_commercial.cli qa
```
Direct dependency versions are those observed in Linux build, not a transitive lock. Windows dependency installation is unverified. If a package cannot be installed do not silently change the dependency baseline; capture the sanitized error. No GPU, Ollama, API key or Streamlit required. Internet may be necessary for installation only.

### Initialize and provision
Close any earlier standalone app servers (Ctrl+C in each server terminal). Do not use the Step 12 key or database for this separate pilot. Use a separate key outside the repository. The CLI refuses a missing key for an existing database during init. Restrict permissions with Windows ACLs and retain a protected separate key backup. Never share the key or passwords.

```bat
set "PEMZI_COMMERCIAL_KEY_FILE=%LOCALAPPDATA%\PEMZI\commercial.key"
python -m pemzi_commercial.cli init
python -m pemzi_commercial.cli provision analyst_a DEMO_A CFO analyst
python -m pemzi_commercial.cli provision reviewer_a DEMO_A CFO reviewer
python -m pemzi_commercial.cli provision auditor_a DEMO_A CFO auditor
python -m pemzi_commercial.cli provision analyst_b DEMO_B CFO analyst
python -m pemzi_commercial.cli provision analyst_c DEMO_A CFO analyst
python -m pemzi_commercial.cli provision risk_a DEMO_A RISK analyst
python -m pemzi_commercial.cli serve
```
Each account prompts for a new distinct 14–128 character password and confirmation. No defaults. Open exactly **http://127.0.0.1:8509** (not localhost). Keep the terminal open. If another terminal is opened, set the key variable again. For CLI operations while the browser server is running, use a separate prompt in the same directory. No other listener is needed. The HTTP server is not TLS-protected, intentionally loopback-only, and never intended for remote access.

## End-to-end practical acceptance
1. Analyst A signs in, downloads sample CSV, uploads it or pastes CSV (not both), confirms synthetic/de-identified classification. Preview should show revenue 1620, expenses 1270, actual profit 350, budget profit 400, variance -50, margin 21.6049%, all NGN million. Source SHA and canonical fingerprint are recorded. Export is not available while PENDING.
2. Sign out; sign in as Reviewer A. Inspect exact snapshot, monthly values, source digest and limitations; explicitly approve. Analyst A may then download XLSX, DOCX, PDF and JSON. Auditor A may inspect and download approved drafts but cannot approve. Exports are plaintext and remain drafts for professional review before circulation. Download only to a protected location.
3. Analyst B, Analyst C, Risk A must not see Analyst A's accounts, even with exact record ID. Reviewers/auditors see records in their assigned tenant/project. Duplicate canonical account submissions are denied within tenant/project; changed data creates a separate case, not an accounting restatement or a replacement of prior approval. Rejected identical submissions remain blocked. No automated ERP update.
4. Analyst A submits fictional policy title `Treasury policy` and text `The treasury cash forecast is prepared every Monday.` Search `When is the treasury cash forecast prepared?` before review: ABSTAIN. Reviewer approves; search returns extractive cited evidence. Another analyst in same scope can search approved policy. Other tenant/project cannot. Submit revised policy with same title and Tuesday; review approves revision and supersedes competing active/pending versions. Reviewer may retire active source. First approved competing version wins; no implicit stale overwrites. Scope-wide knowledge is intentionally shared after approval; raw policy records remain owner/reviewer/auditor accessible.
5. Analyst A proposes `report_audience:board` or `response_style:concise`; reviewer approves. Future accounts submissions retain snapshot metadata; not financial inputs or policy authority. Two fields only; expiry 30 days from proposal, excluded from new recall, not an automatic deletion scheduler. Forget removes preference records, including pending and superseded records, but historical report metadata/exports/backups persist. Other analysts' preferences are not recalled. Response style is metadata only; no generative rewriting.
6. Run original synthetic performance review and board report demo. November profit 120, profit variance -20; separate reviewer approves board report. This demo uses original Steps 8–12, synthetic scratch databases only. This is separate from the uploaded CSV pathway and is explicitly labeled.
7. Inspect scoped audit as reviewer or auditor. Verify global chain from trusted CLI. Halt new submissions and approvals, then restore. Use automated tests for tamper and concurrency rather than modifying operational DB. Do not confuse a halt with cancellation of an already-running operation, or withdrawal of authorized prior downloads.

```bat
python -m pemzi_commercial.cli halt DEMO_A CFO
python -m pemzi_commercial.cli unhalt DEMO_A CFO
python -m pemzi_commercial.cli verify-audit
python -m pemzi_commercial.cli verify-audit --write-anchor "%LOCALAPPDATA%\PEMZI\commercial-anchor-01.json"
python -m pemzi_commercial.cli verify-audit --anchor-file "%LOCALAPPDATA%\PEMZI\commercial-anchor-01.json"
```
Retain anchor independently of operational database and master key. Step 12-derived audit chain has limitations: not immutable, key compromise can undermine authenticity, and truncation detection needs a retained anchor. No automatic anchoring service. Runtime DB `outputs/commercial/security.sqlite3`; encrypted fields, not full database encryption. Reports and downloaded evidence are plaintext; financial preview and policy text are decrypted in process memory. Original synthetic adapter may create plaintext temporary synthetic files. No actual production backup/restore assurance.

## Data contract
CSV UTF-8, exact header: `period,revenue,expense,budget_revenue,budget_expense`. 1–120 distinct monthly rows, period YYYY-MM 2000–2099, nonnegative decimal values in NGN millions, up to four decimals and 1,000,000,000 maximum per cell. No blanks, exponents, formulas, commas embedded in figures, currency symbols, duplicate periods. Strict bounds reject oversized bodies; CSV <=100,000 bytes, form body <=400,000 bytes. Missing months flagged; totals only cover supplied periods. Zero revenue => undefined margin. Profit-variance percentage only for positive budget profit. Variance sign convention F positive/U negative; expense variance = budget minus actual. Decimal calculations cross-checked against Step 9 float variance at 4 decimals. XLSX stores numerical cells as Excel numbers, subject to Excel precision; JSON retains exact decimal strings. No independent ledger reconciliation, liquidity or solvency conclusions. Reports contain summary and limitations; outputs not audited financial statements or IFRS-compliant accounts.

## Operator QA and version control
`python -m pemzi_commercial.cli qa` returns 12/12 mock model attempts and 40/40 mock prompt attempts; these cannot qualify a live model. Original regression suites live under `vendor/<folder>/tests`. Run from project root with `python run_regressions.py`; it spawns independent processes and sets fixed packaged PYTHONPATH. No live network calls are necessary. No commercial security claim is based on mock results.

Check `git check-ignore outputs/commercial/security.sqlite3` and `git ls-files outputs/commercial` (second blank). Stage only reviewed code, sample, governance, tests, vendor source and manifests. Review `git diff --cached --stat` and `git diff --cached --name-only`; secret scan privately. Commit `STEP 13 - Unified CFO AI pilot RC1`. If unused, tag `v1.0.0-rc1`, push main and tag. Do not stage databases, key files, audit anchors, outputs, `.env` or unreviewed prior workbench files; never move existing tags. `STEP13_GITIGNORE_SNIPPET.txt` may be appended to root `.gitignore` as defense in depth. Local `.gitignore` also included.

## Known release blockers
No independent penetration test or privacy assessment, MFA/SSO, TLS, OS tenant isolation, full DB encryption, KMS/rotation, continuous monitoring, robust backups/restore, enforced data-classification detector, production ERP connector, production resource/retention controls, full deployment dependency lock/SBOM or migration. Local operator can bypass through direct filesystem/Python access. Old apps remain outside gateway. De-identified inputs are not automatically verified. No general LLM chat, live model calls, real multi-agent execution, unrestricted SQL, payment/trading, external sending, live client data or regulatory compliance certification. Policies use extractive matching and reviewer-approved source versions; relevance and applicability still require professional review. No arbitrary financial ratios based on missing inputs. Existing prompt registry and original CFO app not automatically migrated. STEP 14 must establish actual deployment readiness. 
