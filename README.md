# HIPAA compliance lab

A simulated hospital network, assessed against the HIPAA Security Rule. Vulnerability scanners find the technical weaknesses. A small Go tool maps every finding to the HIPAA safeguard it breaks and produces a compliance matrix with automated and manual evidence.

> **Intentionally vulnerable. Lab use only.** Every service is misconfigured on purpose and bound to `127.0.0.1`. Use synthetic data only, never real patient information. Only scan systems you own or have written permission to test.

## Meet the hospital

**Harbor Point General Hospital** is a fictional mid-sized hospital. Its patients, staff and records are synthetic. The network is typical of a real one:
- **Clinicians** use the EHR to chart visits and look up patients.
- **Radiology** keeps X-rays in a PACS image server.
- **Partner systems** (labs, pharmacies, insurers) pull records through a FHIR API.
- **Nightly backups** go to the hospital's AWS account. Here that account is emulated locally by [Floci](https://floci.io).

Each system was set up the quick way. That's how most real breaches start.

```mermaid
flowchart LR
  staff([Clinicians and front desk]) -->|HTTP :8081, HTTPS :8443| ehr[OpenEMR<br>EHR]
  ehr --> db[(MariaDB<br>patient records)]
  modality([X-ray machines]) -->|DICOM :4242| pacs[Orthanc<br>Radiology PACS]
  viewers([Radiologists]) -->|HTTP :8042| pacs
  partners([Labs, pharmacies, insurers]) -->|HTTP :8080| fhir[HAPI FHIR<br>health-data API]
  fhir -->|nightly export| s3[(S3 bucket<br>harbor-point-backups)]
  subgraph aws [AWS account, emulated by Floci :4566]
    s3
    kms[KMS key<br>for PHI]
    iam[IAM users<br>backup-svc, it-admin]
  end
  scanners{{nmap, Nuclei, OWASP ZAP}} -.->|assessment| ehr & pacs & fhir
  cloudcheck{{cloud/check.sh}} -.->|assessment| aws
```

`lab/seed/seed.sh` fills it with a synthetic patient population (Python standard library, same result every run):

| System | Synthetic data |
| --- | --- |
| FHIR API | 250 patients, 24 staff, 764 visits, 413 diagnoses (ICD-10), 3,203 vitals and labs (LOINC), 355 prescriptions, 51 allergies |
| PACS | 80 imaging studies (X-ray, CT, MRI, ultrasound, mammography), 190 images |
| EHR (OpenEMR) | The same 250 patients |
| Cloud backup | A 1,069-record bulk export of patients, diagnoses, prescriptions and allergies |

Every name, ID, birth date, address, email and phone number is made up. Phone numbers use 555-0100 to 555-0199, which are reserved for fiction. Want more? `python3 seed/generate.py --patients 1000 --studies 300`.

### What an attacker would see

| | |
| --- | --- |
| ![OpenEMR login page served over plain HTTP](docs/screenshots/ehr-login.png) | ![OpenEMR logged in as Administrator using the default admin and pass credentials](docs/screenshots/ehr-logged-in-default-password.png) |
| **EHR login over plain HTTP.** The password crosses the network unencrypted. 164.312(e)(1) | **Logged in as Administrator with `admin` / `pass`,** the install default. 164.312(a)(1), (d) |
| ![OpenEMR patient finder listing 250 patients with phone numbers, birth dates and record numbers](docs/screenshots/ehr-patient-finder.png) | ![FHIR API returning patient names, phone numbers and birth dates](docs/screenshots/fhir-patients-no-login.png) |
| **What the default password unlocks:** all 250 patient records in the EHR. 164.312(a)(1) | **FHIR API with no authentication.** It returns names, phone numbers, emails and addresses to anyone who asks. 164.312(a)(1), (d) |
| ![Orthanc PACS listing imaging studies with patient names, IDs and birth dates, no login](docs/screenshots/pacs-no-login.png) | ![A browser with no AWS credentials displaying the patient backup file](docs/screenshots/cloud-public-backup-download.png) |
| **Radiology PACS with no login.** 80 studies, each carrying the patient's name, ID and birth date. 164.312(a)(1) | **The cloud backup, opened by anyone.** Every patient's name, phone, email, birth date and address. 164.312(a)(1) |

### In the cloud

![Floci console showing the harbor-point-backups bucket with versioning disabled and a nightly folder](docs/screenshots/cloud-backups-bucket.png)

**The backups bucket in the Floci console.** Versioning is disabled, so ransomware or a mistake can overwrite or delete the only copy (164.308(a)(7)(ii)(A)). The bucket is also public, which is why the export above opens for anyone.

`lab/cloud/check.sh` audits the account with the AWS CLI. This is its real output against the lab:

```text
S3 buckets
  low      S3 server access logging is off  (s3://harbor-point-audit-archive)
  medium   S3 Block Public Access is turned off  (s3://harbor-point-backups)
  high     S3 bucket policy makes the bucket public  (s3://harbor-point-backups)
  high     Anyone can download objects without credentials  (http://localhost:4566/harbor-point-backups/nightly/2026-12-01/harbor-point-export.ndjson)
  medium   S3 versioning is off: backups can be overwritten or deleted for good  (s3://harbor-point-backups)
  low      S3 server access logging is off  (s3://harbor-point-backups)
KMS keys
  low      KMS key rotation is off  (kms:1376a5be-0dce-4056-b555-3db848f9f482)
IAM users
  high     IAM user has full admin rights (Action *)  (iam:user/backup-svc)
  high     Admin user can sign in to the console without MFA  (iam:user/it-admin)
CloudTrail
  medium   No CloudTrail trail: API activity is not retained  (cloudtrail)
Wrote 10 findings to ../reports/cloud.jsonl
```

The `harbor-point-audit-archive` bucket was set up correctly for contrast: it passes the public-access and versioning checks, and only its access logging is off.

### The result: a compliance matrix

![Compliance matrix with each HIPAA safeguard, its evidence type and its status](docs/screenshots/compliance-matrix.png)

This matrix combines the cloud findings above with the Nuclei and ZAP sample data in `matrix/testdata`. Running the real scans produces the same report for the live lab.

## What's in it

| Part | Tools | HIPAA tie-in |
| --- | --- | --- |
| Hospital network (`lab/`) | Docker Compose: OpenEMR (EHR), Orthanc (PACS / DICOM), HAPI FHIR (health-data API), MariaDB | The systems that hold ePHI |
| Asset inventory | nmap | 164.308(a)(1)(ii)(A) risk analysis |
| Vulnerability scan | Nuclei | 164.312(a)(1) access control, (e)(1) transmission security |
| Web app scan | OWASP ZAP baseline | 164.312(c)(1) integrity, (d) authentication |
| Cloud account (`lab/cloud/`) | Floci (local AWS: S3, KMS, IAM, CloudTrail) and the AWS CLI | 164.308(a)(7) backups, 164.312(a)(2)(iv) encryption at rest, 164.312(b) audit controls |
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

Requires Docker Desktop or Podman (see [Docker or Podman](#docker-or-podman)), Go 1.22+, nmap and Nuclei (`brew install nmap nuclei`).

```bash
cd lab && docker compose up -d
```

```bash
cd lab && sh seed/seed.sh && sh cloud/setup.sh
```

```bash
cd lab && sh cloud/check.sh
```

```bash
nuclei -l lab/targets.txt -jsonl -o reports/nuclei.jsonl
```

```bash
cd lab && docker compose --profile scan run --rm zap
```

```bash
cd matrix && go run . -nuclei ../reports/nuclei.jsonl -zap ../reports/zap-openemr.json -cloud ../reports/cloud.jsonl && open ../reports/matrix.html
```

The step-by-step walkthrough, with what every command does and why, is in [docs/LESSONS.md](docs/LESSONS.md).

## Planted weaknesses: check them yourself

Before trusting any scanner, confirm each finding by hand. That separates true positives, false positives and the things scanners miss.

**[docs/CHECKLIST.md](docs/CHECKLIST.md)** lists every planted weakness, each with:
- the command to confirm it
- what you should see
- the HIPAA control it breaks

It covers the hospital network: the open PACS, the default EHR password, cleartext logins, a self-signed certificate, unencrypted DICOM, the open FHIR API, the weak database password and missing security headers. It also covers the cloud account: the public backup bucket, the anonymous download, missing versioning, the over-privileged service account, the admin without MFA, the unrotated key and the missing audit trail.

## Docker or Podman

The lab runs on either. Podman is a container engine with the same commands as Docker.

**Why some security teams prefer Podman:**
- **No daemon.** Docker runs a background service (`dockerd`) as root. Anyone who can talk to its socket, `/var/run/docker.sock`, effectively has root on the host. Podman starts each container as an ordinary process, so there is no always-on root service to attack.
- **Rootless by default.** Podman runs containers as your user. If an attacker escapes a container, they land as an unprivileged user, not root.

**The fair caveats:**
- Docker also has a rootless mode. It just isn't the default.
- On a Mac, both run containers inside a Linux virtual machine (Docker Desktop's VM, or `podman machine`). That VM is already a strong boundary between containers and macOS, so the difference matters more on Linux servers than on a laptop.
- Rootless containers can't use ports below 1024 without extra setup. This lab only uses ports above 1024, so it works as is.

To use Podman instead:

```bash
brew install podman podman-compose
```

```bash
podman machine init && podman machine start
```

```bash
cd lab && podman compose up -d
```

Swap `docker` for `podman` in any command in this README or in [docs/LESSONS.md](docs/LESSONS.md).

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
