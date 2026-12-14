# PEMZI CFO AI release gate (RC1)

Scope: unified authenticated local pilot. No real confidential client data, production service, regulatory assurance or external distribution is approved. All release gate decisions must be recorded with evidence and assigned owners; passing synthetic controls is not sufficient to close production risks.

| Gate | Owner (proposed) | Required before production |
|---|---|---|
| Legacy bypass | Technology lead | Only governed deployed entry point; no public developer ports, direct database or filesystem access for clients |
| Identity | Information security | MFA/SSO, password lifecycle, access review, stronger throttling and session controls |
| Tenancy | Technology lead / security | Independent tenant isolation tests, database and storage access enforcement |
| Cryptography | Security | TLS, managed key custody/rotation, backup encryption, full storage protection |
| Data protection | Privacy lead / legal | Data classification, DPIA where applicable, retention and deletion, provider contracts, transfer review |
| Financial accuracy | CFO / product owner | Independent reference datasets, input ledger reconciliation, sign-off on formulas and interpretation |
| AI quality | AI engineer / risk | Independently designed adversarial tests, model and prompt promotion controls; no unsupported conclusions |
| Application integrity | Technology lead | Reproducible dependency lock, SBOM and vulnerability scans, code review and penetration testing |
| Recovery | Operations | Backup restore, recovery objectives, disaster recovery, incident response, safe revision/reprocessing |
| Monitoring | Operations / risk | Security telemetry, immutable external evidence, alerts, resource limits and operational ownership |
| Pilot acceptance | Independent reviewer | End-to-end user acceptance and commercial acceptance in target deployment environment |

The Step 12 risk register is carried forward as an indicative baseline, not rescored on the strength of this RC1. App-level controls do not resolve OS-level access, legacy workbench availability or production privacy requirements. Do not declare production GO until residual critical/high risks are formally treated and independent assurance obtained.
