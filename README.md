# HIPAA compliance lab

A simulated hospital network, assessed against the HIPAA Security Rule. Vulnerability scanners find the technical weaknesses. A small Go tool maps every finding to the HIPAA safeguard it breaks and produces a compliance matrix with automated and manual evidence.

> **Intentionally vulnerable. Lab use only.** Every service is misconfigured on purpose and bound to `127.0.0.1`. Use synthetic data only, never real patient information. Only scan systems you own or have written permission to test.

## Meet the hospital

**Harbor Point General Hospital** is a fictional mid-sized hospital. Its patients, staff and records are synthetic. The network is typical of a real one:
- **Clinicians** use the EHR to chart visits and look up patients.
- **Radiology** keeps X-rays in a PACS image server.
- **Partner systems** (labs, pharmacies, insurers) pull records through a FHIR API.

Each system was set up the quick way. That's how most real breaches start.

```mermaid
flowchart LR
  staff([Clinicians and front desk]) -->|HTTP :8081, HTTPS :8443| ehr[OpenEMR<br>EHR]
  ehr --> db[(MariaDB<br>patient records)]
  modality([X-ray machines]) -->|DICOM :4242| pacs[Orthanc<br>Radiology PACS]
  viewers([Radiologists]) -->|HTTP :8042| pacs
  partners([Labs, pharmacies, insurers]) -->|HTTP :8080| fhir[HAPI FHIR<br>health-data API]
  scanners{{nmap, Nuclei, OWASP ZAP}} -.->|assessment| ehr & pacs & fhir
```

`lab/seed/seed.sh` fills it with six synthetic patients and three synthetic X-rays. Every name, ID, birth date and phone number is made up; 555-01xx numbers are reserved for fiction.

### What an attacker would see

| | |
| --- | --- |
| ![OpenEMR login page served over plain HTTP](docs/screenshots/ehr-login.png) | ![OpenEMR logged in as Administrator using the default admin and pass credentials](docs/screenshots/ehr-logged-in-default-password.png) |
| **EHR login over plain HTTP.** The password crosses the network unencrypted. 164.312(e)(1) | **Logged in as Administrator with `admin` / `pass`,** the install default. 164.312(a)(1), (d) |
| ![Orthanc PACS listing three patients' chest X-ray studies with no login](docs/screenshots/pacs-no-login.png) | ![FHIR API returning patient names, phone numbers and birth dates](docs/screenshots/fhir-patients-no-login.png) |
| **Radiology PACS with no login.** Anyone can browse patients' names, IDs, birth dates and images. 164.312(a)(1) | **FHIR API with no authentication.** It returns names, phone numbers and birth dates to anyone who asks. 164.312(a)(1), (d) |

### The result: a compliance matrix

![Compliance matrix with each HIPAA safeguard, its evidence type and its status](docs/screenshots/compliance-matrix.png)

This matrix was generated from the test sample data in `matrix/testdata`. Running the real scans produces the same report for the live lab.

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

Requires Docker Desktop or Podman (see [Docker or Podman](#docker-or-podman)), Go 1.22+, nmap and Nuclei (`brew install nmap nuclei`).

```bash
cd lab && docker compose up -d
```

```bash
cd lab && sh seed/seed.sh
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

## Planted weaknesses: check them yourself

Before trusting any scanner, confirm each finding by hand. This shows which findings are real (true positives), which are noise (false positives), and what the scanners miss (false negatives). Start the lab first (`cd lab && docker compose up -d`).

| # | Planted weakness | How to check it yourself | What you should see | HIPAA control |
| --- | --- | --- | --- | --- |
| 1 | PACS has no login | `curl -s http://localhost:8042/system`, then open http://localhost:8042 | Server details with no password prompt | 164.312(a)(1) access control |
| 2 | EHR default admin password | Log in at http://localhost:8081 with `admin` / `pass` | You're in as administrator | 164.312(a)(1), 164.312(d) authentication |
| 3 | EHR login over plain HTTP | Run `sudo tcpdump -i lo0 -A port 8081`, then log in from a browser | The password in readable text | 164.312(e)(1) transmission security |
| 4 | Self-signed certificate on 8443 | `openssl s_client -connect localhost:8443 </dev/null 2>/dev/null \| openssl x509 -noout -subject -issuer -dates` | Subject and issuer are the same | 164.312(e)(1) |
| 5 | TLS versions and ciphers | `nmap --script ssl-enum-ciphers -p 8443 127.0.0.1` | Enabled TLS versions and a grade per cipher | 164.312(e)(1) |
| 6 | DICOM unencrypted | `nmap -sV -p 4242 127.0.0.1` | A DICOM service with no TLS | 164.312(e)(1) |
| 7 | FHIR API readable with no login | `curl -s http://localhost:8080/fhir/Patient` | A response, no token asked for | 164.312(a)(1), 164.312(d) |
| 8 | FHIR API writable with no login | The `POST` command below | `201`: anyone can create records | 164.312(c)(1) integrity |
| 9 | Weak database root password | `cd lab && docker compose exec ehr-db mariadb -uroot -proot -e "select user();"` | You're in as root | 164.312(a)(1) |
| 10 | Missing security headers, cookie flags, version leak | `curl -sI http://localhost:8081/interface/login/login.php` | No `X-Frame-Options` or `Content-Security-Policy`, cookies without `Secure`/`HttpOnly`, a `Server:` version | 164.308(a)(1)(ii)(B), 164.312(d) |

Row 8 creates a fake patient:

```bash
curl -s -o /dev/null -w "%{http_code}\n" -X POST http://localhost:8080/fhir/Patient -H "Content-Type: application/fhir+json" -d '{"resourceType":"Patient","name":[{"family":"Testpatient","given":["Lab"]}]}'
```

Notes:
- **Row 3** is why HIPAA requires transmission security: anyone on the network path sees what `tcpdump` shows. The capture uses `lo0`, the loopback interface, because the lab only listens on localhost.
- **Row 9** is real but lower risk: the database has no port open to the host, so only the EHR container can reach it. Network segmentation is acting as a **compensating control**.
- Rows 3 and 9 are the ones scanners are most likely to miss. That gap is why the matrix keeps manual evidence alongside scan results.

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
