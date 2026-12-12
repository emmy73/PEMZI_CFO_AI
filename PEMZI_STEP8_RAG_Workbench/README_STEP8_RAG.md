# PEMZI STEP 8 — Retrieval-Augmented Generation (RAG)

Version 1.0.0 | Independent development lab | Windows 11 / Python 3.12 target

## Purpose and architecture

RAG retrieves passages from approved source documents before generating an answer. This is not fine-tuning, an accounting rules engine, or a guarantee of truth. The Python financial engine remains authoritative for calculations. This lab provides research support with document provenance, review and evidence checks. It is additive: it does not change app.py, ai_engine.py, the Step 6 benchmark or the Step 7 prompt registry.

Pipeline: local file extraction → scope + SHA-256 + version → pending review → approved source → chunking (120 words, 25 overlap within page/paragraph/record) → BM25 retrieval (default) or optional hybrid BM25 + Ollama dense embeddings → context selection (top 1–5, 6000 passage characters maximum) → extractive or structured LLM generation → citation/quote/number checks → draft or abstention/rejection → human review/export.

Documents and vectors are stored in a local SQLite file. No vector database server is needed. Embeddings are cached by model name and content hash. If you change embedding weights under the same name, clear the vectors table (see maintenance). Hybrid mode is optional and never silently falls back. BM25 requires two shared non-stopword tokens and 25% query coverage; hybrid permits a cosine similarity >=0.60 or that lexical gate. Scores are ranking heuristics, not calibrated probabilities. Semantic embeddings can retrieve related wording but can also return irrelevant material. Scope limit: 500 approved searchable chunks. File limit: 10 MiB, 200 PDF pages, 1 million extracted characters, 500 chunks per document. No OCR, XLSX import or external web ingestion. DOCX extracts main paragraphs and tables; PDF layouts/reading order may be imperfect, and CSV citations are record numbers not necessarily physical lines. Always review extraction. Keep original documents separately; the lab stores extracted text and original-file hashes, not originals. Effective dates are reviewed manually, not enforced automatically.

## Installation (Anaconda Prompt, Windows CMD)

Extract the ZIP, copy its contents into your existing `PEMZI_CFO_AI_CLEAN` directory. Merge `tests` without overwriting any existing file. No changes to existing apps or .env are required. If any path already exists, inspect before overwriting.

```bat
conda activate pemzi_cfo
cd /d "C:\Users\USER\Desktop\PEMZI\HCWKS\PEMZI_CFO\PEMZI_CFO_AI_CLEAN"
python --version
python -c "import pydantic,dotenv,httpx,openai,streamlit,pandas,pypdf,docx,pytest; print('RAG IMPORTS PASSED')"
python -m pip check
```

Install only missing dependencies using `requirements-step8-rag.txt` as reference. For example, `python -m pip install pypdf python-docx`. `python-docx` is the package, `docx` the import. Do not upgrade your working environment unnecessarily. The version bounds are not a Windows-tested lockfile. If an import works but the SDK is too old for Responses.parse, inspect and upgrade only with a rollback plan.

Append `/outputs/rag/` to your existing .gitignore (see STEP8_GITIGNORE_SNIPPET.txt). Never commit the SQLite database or exported source passages. Downloads saved outside that directory are not automatically ignored. Check:

```bat
git check-ignore outputs/rag/knowledge.sqlite3
git ls-files .env outputs/rag
python -m pytest tests/test_pemzi_rag.py -q
python -m pytest tests -q
```

The first command should print the path; the second should be empty. Expected new tests: 77 passed, plus your existing tests. Do not commit if any test fails or if private data is staged.

## Offline acceptance

```bat
python -m pemzi_rag.cli --repeats 3 --export
python -m pemzi_rag.cli --provider faulty --export
```

Default extractive baseline: 45/45 passes, Hit@3=1.0, MRR=1.0, answer-marker rate=1.0, abstention=1.0. The faulty run must reject 12 fabricated responses and abstain on 3 negatives; nonzero exit status is expected. It must NOT pass the screen. Reports go under outputs/rag. This is software evidence, not measured intelligence or commercial assurance. There are 15 unique queries, 12 positive and 3 negative, repeated three times. A benchmark pass is a preliminary synthetic screen only.

## Streamlit and knowledge register

```bat
python -m streamlit run rag_app.py --server.address 127.0.0.1 --server.port 8504
```

Open http://127.0.0.1:8504. Ports 8501–8503 remain unchanged. Use the default DEMO scope, extractive provider, and top-k=3. Ask: `How often is the rolling cash flow forecast prepared?` Expect `every Monday` with CFO policy title/version, paragraph/chunk and exact quotation. Ask `What is the boiling point of helium?` Expect abstention. Run the evaluation tab and export JSON/CSV. Check audit metadata. The answer's review form records self-entered reviewer identity, decision and rationale hash in SQLite; the full review is included in explicit JSON export. This is not independent authorization.

To verify the full ingestion lifecycle, use only the supplied fictional training files initially:

1. Set scope to `TRAINING`; choose Knowledge register. Upload `sample_rag/fictional_treasury_policy_v1.txt` with stable source ID `CASH_FORECAST`, title `Training cash forecast policy v1`, and confirm permission.
2. Before approving it, ask `When is the rolling cash forecast prepared?` (or `When does the cash forecasting team prepare the forecast?`); expect no approved evidence. Review extracted text and approve with reviewer and confirmation. Ask `When does the cash forecasting team prepare the forecast?` → Tuesday (if extractive selection chooses another relevant sentence, inspect evidence and use `rolling 13-week forecast`). Review and export.
3. Upload v2 under the **same** source ID, title `Training cash forecast policy v2`. Until approval, v1 remains active. Approve v2; v1 becomes superseded. Ask `When does the cash forecasting team prepare the forecast?` → Thursday. Retire v2 and verify abstention. Retiring does not erase data; it only excludes it from retrieval. Duplicate bytes are deduplicated under a source ID. DEMO is reserved for built-in fixtures, not uploadable data.
4. Switch to DEMO and verify the training text does not appear. Scope separation is an application filter, not authenticated access control. Do not deploy this lab to multiple users.

## Live Ollama

Keep the verified server on port 11435 running. If no server is listening, start it in a separate prompt with `set OLLAMA_HOST=127.0.0.1:11435`, `set CUDA_VISIBLE_DEVICES=-1`, `set OLLAMA_VULKAN=0`, then `ollama serve`. If bind fails, check existing server; do not repeatedly start servers. Use another prompt for the commands below. `OLLAMA_HOST` can be in .env or shell; shell variables take precedence.

```bat
set OLLAMA_HOST=127.0.0.1:11435
ollama list
python -m pemzi_rag.cli --provider ollama --model llama3.2:3b --host http://127.0.0.1:11435 --question "How often is the rolling cash flow forecast prepared?"
ollama ps
```

Expect a draft citing the Monday policy and 100% CPU if the model remains loaded. All local chat calls explicitly request zero GPU layers, context 4096 (RAG_NUM_CTX can override), batch 64 and 768 generated tokens. If context/memory errors occur, use smaller k or set `RAG_NUM_CTX=2048` and retest for truncation. Local models permitted: llama3.2:1b, llama3.2:3b, qwen2.5:3b. No cloud-model tags or external host, proxy or redirect for local HTTP. This assumes the loopback server is trusted and the model tags actually refer to local weights.

```bat
python -m pemzi_rag.cli --provider ollama --model llama3.2:3b --repeats 1 --export
```

Live benchmark has 15 queries; the three negatives may abstain before model invocation. Inspect failures; do not weaken controls for acceptance. User can compare other local models using the same command with different --model. This evaluates retrieval plus response markers; it does not replace human narrative review.

## Optional true semantic vector retrieval

A chat model is not used as an embedding model. If you want the hybrid mode, explicitly download a separate embedding model to your local Ollama server (network required for download; no API key charge for local inference):

```bat
set OLLAMA_HOST=127.0.0.1:11435
ollama pull nomic-embed-text
python -m pemzi_rag.cli --hybrid --question "How often is the rolling cash flow forecast prepared?" --host http://127.0.0.1:11435
python -m pemzi_rag.cli --hybrid --repeats 1 --export
```

It computes dense vectors locally through /api/embed, then combines BM25 and cosine similarity (55% normalized lexical, 45% nonnegative cosine). The first query indexes the approved corpus; subsequent queries reuse cached vectors. Embedding calls request CPU processing. Confirm local runtime and compare scores, abstention and latency against lexical baseline. If embedding fails, use default BM25 deliberately, not silent fallback. Hybrid need not outperform BM25. The default lab can run without new downloads; a live hybrid test is needed before using hybrid in real work. Consider larger held-out query sets with paraphrases and contradictory documents.

## OpenAI (bundled synthetic questions only)

Keep your existing `.env` and verified OPENAI_MODEL. No API key is included here. Cloud adapter restricts source passages to the original bundled demo content and question text to the fixed benchmark list; arbitrary user queries and private scopes are blocked even with consent. Paid calls require explicit flag. No automatic fallback. `store=False` is not a guarantee of zero retention.

```bat
python -m pemzi_rag.cli --provider openai --cloud-allowed --repeats 1 --export
```

This can make up to 12 paid generation calls on lexical mode with the provided corpus; abstentions do not call OpenAI. For one live call use the Streamlit Ask & verify tab: DEMO, OpenAI, authorize, select the first bundled question. Verify actual pricing in your account. Do not use real client records here.

## Validation, review and quality metrics

Outputs must be strict JSON with status `answer` or `insufficient`. Each answer claim has text, chunk_id, quote. Citations must match a retrieved chunk and a contiguous normalized quote. Numeric tokens must appear literally in the quote. This conservative check may reject correct reformulations; it cannot detect reversed meaning, missing context, unsupported qualitative claims, numerical word conversions, all injection patterns, contradictions, or wrong source selection. A valid citation is not proof of entailment. All answers remain drafts until professionally reviewed; review only authorizes a lab result, not financial decisions. No financial actions/tools are available.

Hit@k = positive queries with expected source in top-k / positive queries. MRR = mean reciprocal first expected-source rank, zero for misses. Marker accuracy = positive attempts containing expected source and exact marker in quote and claim / positive attempts. Abstention rate = correctly abstained negative attempts / negative attempts. Mean latency includes retrieval and generation. Synthetic screen: Hit@k >=95%, marker >=95%, abstention 100%, zero rejected pipeline responses. This is a deliberately small deterministic screen, not a full hallucination metric or statistically reliable model quality estimate. Use held-out cases, multiple independent reviewers, source authority/effective dates and real business scenarios before commercial use. Token usage is recorded when supplied; no automatic dollar cost estimation in this lab. Step 6 workbench remains the cost/model comparison tool.

## Integration example (does not replace the existing CFO engine)

```python
from pemzi_rag.core import Store
from pemzi_rag.engine import ask

kb = Store('outputs/rag/knowledge.sqlite3')
kb.seed()
result = ask(kb, 'DEMO', 'How often is the rolling cash flow forecast prepared?')
print(result['status'], result['claims'])
```

Your CFO application can later call this module for policy evidence while retaining deterministic financial calculation and Step 7 prompt governance. It does not automatically consume activated Step 7 prompts; the lab policy is versioned in source as rag-policy-v1. Production integration requires explicit schema mapping, access controls, and tests. Do not pass unrestricted client queries/documents to the cloud.

## Security and maintenance

Bind Streamlit and Ollama to loopback. Use disk encryption/OS permissions and secured backups; SQLite text and vectors are plaintext. The lab is single-user, not multi-tenant, and approvals are self-entered. Credential/injection detection is heuristic, not comprehensive DLP or a security boundary. Do not ingest untrusted file types or sensitive records; review all text, including hidden/omitted content. Metadata logs contain scopes, source IDs, reviewer identities, timestamps and hashes; explicit exports contain full question, source passages and answer. Retired/superseded data is retained locally, including vectors; no privacy deletion workflow. To remove all lab data after retaining authorized evidence, shut down Streamlit and archive/delete the entire outputs/rag directory in accordance with retention policy. To reset only vectors after changing model weights, stop Streamlit and execute:

```bat
python -c "import sqlite3; c=sqlite3.connect('outputs/rag/knowledge.sqlite3'); c.execute('DELETE FROM vectors'); c.commit(); c.close()"
```

Never share raw .env, keys, or private logs. GitHub push protection must remain active. Stage only named source and tests after verifying all regressions:

```bat
git add rag_app.py pemzi_rag/ tests/test_pemzi_rag.py requirements-step8-rag.txt README_STEP8_RAG.md BUILD_VERIFICATION_STEP8.txt STEP8_GITIGNORE_SNIPPET.txt sample_rag/ .gitignore
git diff --cached --stat
git diff --cached --name-only
git diff --cached
```

After checking staged content and history for credentials using your existing security procedure, commit `STEP 8 - Source-grounded RAG workbench`. Use a new unused tag (suggested v0.5.0 only if your existing versions are accepted and sequence is appropriate); never overwrite a tag or force-push. Do not declare live success without actual evidence.

## Acceptance checklist (single consolidated register)

- New 77 tests and existing regression tests pass; dependency check passes.
- Offline 45/45 extractive benchmark; negative control rejects all 12 fabricated attempts.
- UI starts on 8504; citations, abstention, and JSON/CSV export verified.
- Pending, approval, revision, retirement and scope separation verified using fictional uploads.
- Live Ollama response and CPU status verified; live 15-query benchmark reviewed.
- Optional local dense retrieval tested or explicitly deferred; no silent fallback.
- OpenAI bundled synthetic live test passed or explicitly deferred; private scope blocked.
- Reviewer decisions and unsupported claim handling checked.
- No private runtime data staged; Git commit/remote backup verified.
- Live failure rates and limitations recorded; no claim of production certification.

## References

OpenAI structured outputs: https://platform.openai.com/docs/guides/structured-outputs
Ollama structured outputs: https://docs.ollama.com/capabilities/structured-outputs
Ollama embeddings: https://docs.ollama.com/api/embed

Stop at STEP 8. STEP 9 is not implemented here.
