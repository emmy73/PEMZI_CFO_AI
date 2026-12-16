# STEP 14 release gate — local pilot versus production

Status: production NO-GO. This is a local, synthetic or properly de-identified pilot candidate only.
Do not treat a passing automated screen as independent security, financial or legal certification.

| Gate | Required evidence | Proposed accountable owner |
|---|---|---|
| Source control | Reviewed commit, source diff, immutable new candidate tag, clean tested source | Technology lead |
| Windows tests | 38 application, 488 vendor, 6 additional assurance, 34 required document-import tests (plus optional legacy DOC); pip check | Engineering |
| Browser UAT | Real browser login after reset; CSV upload; document preview, reconciliation and approval; reviewer approval/rejection; 4 downloads; isolation | Product owner |
| Financial accuracy | Independently prepared reconciliation against reference datasets, signs, zero denominators, missing months | CFO |
| Dependency assurance | Exact environment inventory, advisory results, SBOM, reviewed remediation, no unaccepted critical/high findings | Security |
| Operational recovery | Protected backups, separate key/anchor custody, isolated restore, session revocation, agreed measured RTO/RPO | Operations |
| Production identity | MFA/SSO, lifecycle management, throttling, security monitoring | Security |
| Deployment boundary | No legacy access, OS/database isolation, service account, TLS, network restrictions, load test | Technology lead |
| Key management | Managed encryption, key rotation, backup encryption, no shared operator secrets | Security |
| Privacy | Applicable Nigerian privacy obligations and data processing agreements independently assessed | Privacy/legal |
| Independent assurance | Penetration test, code review, incident exercises, signed closure of material risks | Independent assessor |
| AI readiness | Actual data agent and live model qualification only if separately implemented, evaluated and authorized | AI/product owner |
| Release approval | Executive sign-off on exact build, scope and residual risks | Governing body |

No public deployment instructions are supplied: the application currently enforces loopback and HTTP, not production TLS. Do not change bind address to 0.0.0.0 or weaken Origin/CSRF checks. The local operator has full trust and filesystem access; production client isolation is not established. The existing workbench servers must remain stopped. The guard detects only TCP listeners on 127.0.0.1 ports 8501–8509, not every possible alternate host or port.
