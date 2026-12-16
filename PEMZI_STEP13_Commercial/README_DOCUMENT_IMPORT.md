# PEMZI CFO AI — Document ingestion upgrade (local pilot)

This overlay targets the STEP 13 application with the STEP 14 browser fix and renamed `assurance/pemzi_operator.py`. It adds a separate **Import financial documents** workflow, preserving existing CSV upload and all existing database schema, role boundaries, key and approval semantics. It is not an independent production approval. Use only synthetic or properly de-identified documents. Do not rerun the old STEP 14 installer.

## Install (Windows 11 / existing environment)

Stop the server. Back up the operational database with the existing operator tool, retain the original key and anchor independently. In the existing project directory and `pemzi_commercial` Conda environment:

```bat
python "%USERPROFILE%\Downloads\apply_pemzi_document_import.py" --check
python "%USERPROFILE%\Downloads\apply_pemzi_document_import.py"
python -m pip install -r requirements-document-import.txt
python -m pip check
python -m pytest tests/test_document_import.py -q
python -m pytest tests/test_commercial.py tests/test_step14_assurance.py -q
python assurance/run_release.py --browser
```

Use the actual installer path if saved elsewhere. The installer checks normalized source hashes and refuses to overwrite unexpected edits. No old environment, key, database or accounts are recreated. It backs up changed files under ignored `outputs/document_import/patch-backups/`, writes a local source inventory and is idempotent. Inspect the exact diffs before Git staging. Historical `SOURCE_SHA256.json` remains historical, not a signature of the upgraded baseline.

Expected: 34 required document-import tests pass; one optional legacy DOC test skips unless `PEMZI_ANTIWORD_EXE` is configured. With the optional converter correctly installed, 35 pass. Previous 532 automated cases remain required. New native browser screen expects 13 checks (was 10); the consolidated runner includes the document-import tests. The runner still reports production NO_GO.

## Launch and use

```bat
set "PEMZI_COMMERCIAL_KEY_FILE=%LOCALAPPDATA%\PEMZI\commercial.key"
python assurance/pemzi_operator.py preflight
python assurance/pemzi_operator.py serve
```

Use the existing `analyst_a` account at http://127.0.0.1:8509. Keep the server terminal running. Upload a file from `samples/document_import/` in **Import financial documents**, select `NGN millions`, and confirm classification. The review page displays all bounded extracted evidence, source locators, SHA-256 and proposed normalized CSV if exactly one complete structure is recognized. Verify every amount and accounting definition against the original, correct normalized CSV if needed, attach evidence IDs to each period, and record a reconciliation note. Confirm the review. The existing independent reviewer must compare to the retained original, verify the hash, review the source evidence and approve before report export. Export metadata contains source document hash, format, units and review warning; JSON also contains the encrypted-record provenance as authorized plaintext export. Treat exported files as sensitive even when the store is encrypted.

Reference figures (NGN millions): revenue 1620, expense 1270, operating profit 350, budget profit 400, profit variance -50, margin 21.6049%. All nine test fixtures contain the same fictional amounts; the existing duplicate-submission rule will reject the same normalized dataset in a single scope, even if uploaded in another file format. Use an isolated test store for trying every format, or use different valid synthetic periods, not invented adjustments to the original. Never clear the working store just to test duplicates.

## Input types and scope

- XLSX: visible worksheet cells, exact row and sheet references. Formulas are displayed literally and never executed; use a reconciled values-only export. Hidden sheets are omitted with warnings. External Office relationships, macros and embedded OLE objects are rejected.
- DOCX: top-level body tables and paragraph text. PPTX: slide text and table cells (slide part numbering). Images, chart data, notes, headers/footers and tracked-change interpretation are not supported.
- PDF: extractable text with layout heuristics and page/line references. Scans, image-only pages and unsupported layouts need OCR outside PEMZI or verified transcription. No OCR component is bundled.
- CSV, TSV, UTF-8 TXT (pipe, tab or layout-spaced text), JSON array of canonical records. Existing strict CSV route remains unchanged.
- DOC: OPTIONAL, legacy Antiword text parser. An IT/security-approved local executable and its character-map resources must already be installed; set `PEMZI_ANTIWORD_EXE` to its absolute executable path before starting server. Example syntax: `set "PEMZI_ANTIWORD_EXE=C:\ApprovedTools\antiword\antiword.exe"` (illustrative path only). Validate the optional test on that machine. Do not download random binaries. The safer default is trusted manual conversion to DOCX or searchable PDF. Antiword is not an OS sandbox; legacy files are temporarily written to the operator's temporary directory and removed on normal completion. No legacy Office automation or macro execution. Disable by clearing the variable. XLS, PPT, RTF, ODT, ODS, HTML, images and other unsupported formats require conversion to supported formats; no arbitrary file execution.

Automatic proposal recognizes one complete monthly table with headers matching the five supported fields (in any order), or one simple transposed table with `Metric`/`Line item` and YYYY-MM columns. Other layouts, multiple candidate tables, extra line items, mixed units, formula cells, missing budgets, negative amounts, duplicate periods or ambiguous totals require explicit human mapping or a better source export. No missing amounts are imputed. User-selected source units must apply consistently (NGN, NGN thousands or NGN millions). No exchange rates, currency detection, annual-to-monthly allocation, sign inference, or conversion that loses precision. Financial engine scope is the existing five fields only, not full IFRS statements, balance-sheet, cash-flow or group consolidation analytics. Extracted evidence can include other information but it is not used in unsupported analyses.

## Security boundaries and limitations

4 MiB upload, 50 PDF pages/slides, 40 worksheets, 60 columns, 1000 evidence rows and 48 KB evidence, bounded Office ZIP entries and expanded size; split oversized documents. Existing non-document POST limit remains 400000 bytes. Local extraction subprocess with 35-second timeout and one parser slot per process, Linux resource limit only; Windows parser has no hard OS-level memory or network sandbox. No generative AI, network retrieval or document instructions are executed. Temporary raw upload spooling may occur through the existing multipart implementation; originals are not permanently saved by the application. Preview token encrypted, session-bound and expires in 15 minutes; submitted evidence, mapping, note and normalized data are encrypted with the existing gateway. Audit records source hashes and actions. Evidence is bounded; manual attestation does not independently establish numeric correctness. Preserve source originals separately in approved protected custody. No malware scan, comprehensive parser penetration test, or vulnerability remediation certification is included. Re-run dependency vulnerability scan/SBOM and independent security assessment before approving any new real-data scope.

## Commit and release

Review `git status` and staged diffs. Stage only the new source, tests, README, reviewed additive dependency file, revised assurance files and exact fictional fixtures under `samples/document_import/`. Existing global ignore patterns may exclude fixtures; force-add only the known synthetic files after inspection. Do not stage backups, keys, operational data, uploaded documents, audit reports or the old installer. Preserve RC1/RC2/RC3 tags; create a new unused release candidate tag only after target-machine tests and reviewed dependency evidence. No deployment programme advancement is authorized by this overlay.

## Batch import upgrade
Select 1–5 files, each up to 4 MiB, total up to 16 MiB. All files must have the same NGN scale, reporting entity and scope. Combined evidence remains limited to 48,000 bytes/1,000 rows and the encrypted preview to 100,000 characters. Separate batches are required for larger extracts. One source failure rejects the whole preview. Identical files are rejected. Complete, unambiguous, non-overlapping monthly tables are combined; overlapping periods or incomplete/ambiguous tables require manual mapping (no automatic summation). Evidence IDs are unique across the batch; documents are identified by upload order and SHA-256, and the batch fingerprint is a hash of the ordered manifest. Retain all originals. This does not implement multi-company consolidation or new financial statement metrics.

XLSX passive hyperlinks and recognized external workbook reference metadata are accepted but not dereferenced; openpyxl uses keep_links=False and data_only=False. Formula cells are not evaluated. Macros, DDE/OLE links, ActiveX, embedded objects and unrecognized external relationships remain blocked. Word/PowerPoint external relationships remain blocked. Export a new values-only workbook if necessary. This is not a malware scanner or OS sandbox.

Run `python -m pytest tests/test_document_batch.py -q` (18 tests), then `python assurance/run_release.py --browser` (16 native checks expected). If the optional Antiword executable is not installed, clear `PEMZI_ANTIWORD_EXE` in the current prompt (`set "PEMZI_ANTIWORD_EXE="`). Do not configure an illustrative path.
