# PEMZI Security and AI Governance Policy — proposed development baseline

**Scope:** Step 12 local synthetic security gateway. Not approved for real customer data, internet exposure or autonomous financial transactions. The previous Streamlit workbenches remain separate trusted-operator development tools and must not be exposed to clients. The trusted OS operator can access source, keys and databases. Authentication protects the gateway interface, not an adversary with filesystem/code access.

## Governance and accountability

The Board (or founder acting in that capacity) approves risk appetite, AI use cases and exceptions. The product owner owns permitted objectives, acceptance and financial accuracy. Engineering implements controls and tracks dependencies. Information security owns access, cryptography, incident response and release security. Privacy lead/DPO (where required) oversees data inventory, lawful bases, retention, rights, transfer assessments and breaches. Independent internal audit or external reviewer tests control design and operating effectiveness; developers do not self-certify production security. Named owners and approval dates must be recorded before release. This is a proposal; no person or governing body has signed it.

## Data classification and permitted use

| Classification | Examples | Rule |
|---|---|---|
| Public | Published corporate information | Verified public sources; citation and license review |
| Internal | Non-sensitive internal procedures | Authorized users; access logging |
| Confidential | Management accounts, contracts, client records | Production-approved isolated environment only; no Step 12 input |
| Restricted | Credentials, personal identifiers, payroll, bank details | Least privilege, secret manager, encryption, privacy assessment; no Step 12 input |
| Synthetic | Bundled fictional accounts and policies | Permitted in the Step 12 gateway |

No LLM network calls are implemented in the gateway. It selects the rules planner and exact synthetic objectives and periods. This is an application behavior, not OS-level egress isolation. No free-text prompts, SQL, code, URLs, credentials or customer document uploads are accepted in workflow inputs. No payments, trades, external sends or unrestricted agent execution. Previous labs do not inherit these protections.

## Access, segregation and operational security

One account maps to one tenant/project and one role. Analyst submits and sees own jobs; reviewer sees scoped jobs and approves/rejects; auditor sees scoped jobs and metadata, cannot execute. Local OS operator provisions/disables accounts, halts scopes, verifies audit chains and quarantines uncertain operations. No web admin interface. Use separate passwords and Windows accounts in future production; never share a reviewer password. Current 14–128-character passwords, Argon2id, five-failure lockout for 300 seconds, single active token per account, absolute 30-minute expiry. Unknown accounts share one lockout bucket. No MFA, SSO, password reset, IP throttling or production identity lifecycle. No application user may directly open SQLite files or previous labs in a deployed environment; that isolation is not implemented by this local lab.

## Cryptography and key custody

Random 32-byte master key stored outside repository and runtime DB; HKDF-SHA256 domain separation derives AES-256-GCM and HMAC-SHA256 keys. Job payloads authenticated and encrypted with fresh nonces and row/state metadata AAD. Passwords hashed, tokens stored as SHA-256 hashes. Account, tenant, objective, period, status and audit metadata remain visible in SQLite. Earlier modules create temporary plaintext synthetic files, removed on normal completion; crashes may leave scratch files. Reports downloaded by users are plaintext. Windows ACLs, disk encryption, KMS, key rotation, backup encryption and secure deletion remain production tasks. Do not lose the original key; without it, encrypted job data cannot be recovered. No automatic key rotation implemented. Backups and key escrow must be independently secured and restoration verified. Do not back up while writes are active using ordinary file copying.

## Audit and recovery

HMAC chain covers event sequence, prior MAC, timestamp and metadata. Verify at startup and on gateway operations. Authenticated denials recorded without guessed IDs or payloads. Unknown/invalid session requests and lockout attempts are not comprehensively recorded; this is not a SIEM. Store the chain-head anchor independently; an intact truncated chain cannot be distinguished without a trusted earlier anchor. Full rollback of database+anchor or attacker with key is outside the guarantee. Jobs use atomic state claims and one objective per tenant/project/period; failed/rejected jobs cannot be automatically resubmitted. Emergency halt blocks new work and new approvals, not an operation already claimed. Confirm workers stopped before quarantine. No automated replay or external transactions. Retain audit anchors outside the runtime folder and repository. No automated audit retention or backup jobs in this module.

## Incident response playbook

1. Identify affected tenant, scope, operation, time and evidence; classify incident and appoint owner.
2. Halt affected scope; stop workers if required, disable compromised account, revoke credentials through provider where applicable. Do not delete evidence or automatically replay interrupted work.
3. Preserve database and trusted audit anchor using approved forensic procedures; verify chain, compare job IDs and approval/report evidence. Do not copy secrets into chat or Git.
4. Investigate root cause and scope; document actual exposure, financial impact, affected users, control failure and remediation.
5. Privacy lead assesses statutory notification obligations and deadlines, including Nigeria Data Protection Act 2023 and applicable NDPC guidance. Escalate promptly; do not wait for engineering closure to start legal assessment.
6. Restore from verified backup and original protected key if needed; test integrity and access controls offline. Obtain authorized risk-owner sign-off before unhalting. Record lessons learned and updated test cases.

## Production release gates (not yet met)

- Independent threat model, code review and penetration testing; no unresolved critical/high issues unless governing body formally accepts an appropriately bounded exception (never allow known cross-tenant disclosure or approval bypass).
- Authenticated multi-tenant backend; legacy tools inaccessible except through governed service boundary; MFA/SSO, role lifecycle, TLS, hardened deployment, secrets manager and key rotation; encryption at rest and in transit.
- Complete privacy inventory, lawful basis, notices, retention and deletion process, DPIA when required, controller/processor arrangements and approved transfer mechanisms; legal review of sector-specific rules.
- Signed release and pinned/locked dependencies, dependency/vulnerability scanning, SBOM, secrets scanning, artifact provenance, least-privilege CI/CD; no secrets or runtime records in Git.
- Realistic finance, RAG, agent and adversarial test datasets; independent validation and human approval; costs, quotas, hard execution timeouts, availability, load tests and recovery drill.
- Enforced central logs, alerting and independently retained anchors; business idempotency and transaction reconciliation; approved backup/RTO/RPO, tested recovery, incident escalation and monitoring.
- Named accountable owners, updated risk register, policy and customer contract sign-offs. Security approval is separate from commercial readiness and certification.

## References for review

NIST AI RMF: https://www.nist.gov/itl/ai-risk-management-framework
OWASP LLM risks: https://genai.owasp.org/llm-top-10/
OWASP agentic risks: https://genai.owasp.org/top-10-for-agentic-applications-2026/
OWASP password storage: https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html
ISO/IEC 42001: https://www.iso.org/standard/42001
Nigeria Data Protection Commission: https://ndpc.gov.ng/
