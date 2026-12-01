# HIPAA compliance lab

A simulated hospital network, assessed against the HIPAA Security Rule. Vulnerability scanners find the technical weaknesses. A small Go tool maps every finding to the HIPAA safeguard it breaks and produces a compliance matrix with automated and manual evidence.

> **Intentionally vulnerable. Lab use only.** Every service is misconfigured on purpose and bound to `127.0.0.1`. Use synthetic data only, never real patient information. Only scan systems you own or have written permission to test.

## What's in it

| Part | Tools | HIPAA tie-in |
| --- | --- | --- |
| Hospital network (`lab/`) | Docker Compose: OpenEMR (EHR), Orthanc (PACS / DICOM), HAPI FHIR (health-data API), MariaDB | The systems that hold ePHI |
| Asset inventory | nmap | 164.308(a)(1)(ii)(A) risk analysis |
| Vulnerability scan | Nuclei | 164.312(a)(1) access control, (e)(1) transmission security |
| Web app scan | OWASP ZAP baseline | 164.312(c)(1) integrity, (d) authentication |
| Compliance matrix (`matrix/`) | Go, standard library only | Maps findings to 45 CFR 164.308 to 164.312 and NIST CSF 2.0 |

## How the mapping works

Scanners don't know about HIPAA, but most of their findings carry a **CWE** (Common Weakness Enumeration) ID. `matrix/mapping.csv` links CWEs and Nuclei tags to HIPAA controls. For example:

- CWE-319, cleartext transmission → 164.312(e)(1) transmission security
- CWE-1392, default credentials → 164.312(a)(1) access control
- CWE-89, SQL injection → 164.312(c)(1) integrity

Controls that no scanner can test, such as physical access, backups and policies, are marked **manual**. They take their evidence from `matrix/manual.csv`. Nothing scan-based claims to cover them.

Each control ends up with one of these statuses:
- **Not met:** a finding above info severity is mapped to it
- **No issues found:** scanned, and clean. This is deliberately not called "compliant".
- **Needs manual review:** no evidence yet
- a manual status, such as Partially met

## Quick start

Requires Docker Desktop, Go 1.22+, nmap and Nuclei (`brew install nmap nuclei`).

```bash
cd lab && docker compose up -d
```

```bash
nuclei -l lab/targets.txt -jsonl -o reports/nuclei.jsonl
```

```bash
cd lab && docker compose --profile scan run --rm zap
```

```bash
cd matrix && go run . -nuclei ../reports/nuclei.jsonl -zap ../reports/zap-openemr.json && open ../reports/matrix.html
```

The step-by-step walkthrough, with what every command does and why, is in [docs/LESSONS.md](docs/LESSONS.md).

## Regulations and references

- HIPAA Security Rule, 45 CFR Part 164 Subpart C (164.308 administrative, 164.310 physical, 164.312 technical safeguards)
- HITECH Act and the Breach Notification Rule, 45 CFR 164.400 to 414
- NIST SP 800-66 Rev. 2, implementing the HIPAA Security Rule, mapped to NIST CSF
- NIST Cybersecurity Framework 2.0
- HHS 405(d) Health Industry Cybersecurity Practices, and the HHS Healthcare Cybersecurity Performance Goals
- MITRE CWE, https://cwe.mitre.org

HHS proposed major changes to the Security Rule in January 2025. Check their status before relying on the "required" versus "addressable" distinction.

## Skills shown

Vulnerability scanning and validation, web application testing, asset discovery, regulatory control mapping, evidence-based compliance reporting, secure output encoding (the HTML report escapes scanner text), container networking and segmentation, and Go.
