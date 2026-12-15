# PEMZI STEP 14 — Windows release assurance overlay

For existing STEP 13 Commercial RC1 only. No new environment, database, or key required. Apply while the server is stopped. Do not re-provision accounts. Use only synthetic or properly de-identified data.

From Anaconda Prompt in PEMZI_STEP13_Commercial, run the standalone `apply_step14.py` downloaded alongside this guide (use its full path if in Downloads). The script patches three narrow source tokens, recognizes previously applied fixes, adds the release utilities, preserves backups under ignored outputs/step14, and creates a local normalized source inventory (not a signed baseline). It refuses conflicting utility files. Review `git diff` and the new files. Existing historical SOURCE_SHA256.json is not silently replaced.

```
conda activate pemzi_commercial
cd /d "C:\Users\USER\Desktop\PEMZI\HCWKS\PEMZI_CFO\PEMZI_CFO_AI_CLEAN\PEMZI_STEP13_Commercial"
python "%USERPROFILE%\Downloads\apply_step14.py"
set "PEMZI_COMMERCIAL_KEY_FILE=%LOCALAPPDATA%\PEMZI\commercial.key"
python assurance/pemzi_operator.py account-status analyst_a
python reset_pemzi_password.py analyst_a
python assurance/pemzi_operator.py preflight
```

Reset only if needed; passwords are entered interactively. Stop all PEMZI servers before running the isolated browser test. Run `python -m pytest tests/test_step14_assurance.py -q`. Expected six tests. Run `python -m pip check`, `python -m pytest tests/test_commercial.py -q` (38), `python run_regressions.py` (488), `python -m pemzi_commercial.cli qa` (12/12 and 40/40). The release runner records these and the assurance checks under outputs/step14. For native browser testing install Playwright and its Chromium browser in the environment (or set PEMZI_TEST_CHROMIUM to the path of an installed Chromium executable), then run `python assurance/run_release.py --browser`. The test creates a temporary store and fresh random passwords; it refuses to run if port 8509 is occupied. It does not use or change your existing accounts. Without --browser the automated screen remains BLOCKED. The browser test was attempted in the build runtime but local browser navigation was blocked by administrator policy; Windows verification is outstanding.

Start the existing pilot with `python assurance/pemzi_operator.py serve`; keep the terminal open, then use Edge InPrivate at http://127.0.0.1:8509. The operator script refuses missing key/database and detected local listeners on ports 8501–8509. Verify working-account login, sample CSV upload, reviewer approval, all four exports, logout and scope restrictions. Do not provision existing accounts. If login denied use account-status and reset only if necessary, reload login page to obtain a fresh CSRF token, then retry. Do not share passwords or keys.

Backup (server stopped): `python assurance/pemzi_operator.py backup "D:\PEMZI_PROTECTED_BACKUPS"` (example external protected drive path; choose a real encrypted location). This uses SQLite backup, verifies integrity and original audit anchor on the copy, records hash, never copies key. Metadata is not encrypted by this utility; use protected storage. Preserve key and audit anchor separately. Do not serve the backup or copy it over your current store; a real restore requires operator review, a separate recovery directory, and revocation of restored sessions. Automated synthetic recovery test verifies restoration, rejection of wrong key, session revocation and approved JSON result. No production recovery certified.

Dependency scan on workstation: record `python -m pip freeze` in ignored evidence folder. Install pip-audit in a separate tooling environment, scan the inventory of the application environment and output JSON and CycloneDX JSON; advisory access requires network. Do not use --fix blindly. Re-test after any dependency change. Inventory alone is not a dependency lock. No vulnerability scan was performed here.

`assurance/RELEASE_GATE.md` states manual production gates; release runner always reports production NO_GO. Review and commit only intended source; retain v1.0.0-rc1, use a new unused candidate tag after successful Windows and browser acceptance. No STEP 15 advancement.
