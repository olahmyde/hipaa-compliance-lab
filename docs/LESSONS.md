# Lessons: build and assess the hospital lab

Run every command yourself, in order. Each step says what it does and why it matters for HIPAA and for the Security+ / CySA+ exams. Commands assume you start in the `hipaa-compliance-lab` folder.

---

## Lesson 1: stand up the hospital network

```bash
open -a Docker
```

Docker runs each system in its own container: a small, isolated computer that shares your Mac's kernel. Wait for the whale icon to settle.

```bash
cd lab && docker compose up -d
```

`compose` reads `docker-compose.yml` and starts every service in it. `-d` (detached) gives you your terminal back. The first run downloads the images, a few GB, so give it time.

```bash
docker compose ps
```

This lists the running containers and their ports. You should see `ehr-db`, `openemr`, `pacs` and `fhir`.

What each one is:

| Service | Real-world role | Open it |
| --- | --- | --- |
| `openemr` | EHR: patient records, scheduling, billing | http://localhost:8081, login `admin` / `pass` |
| `ehr-db` | The EHR's database. It has no port mapping, so only `openemr` can reach it. | (none) |
| `pacs` | Stores radiology images and speaks DICOM, the medical imaging protocol | http://localhost:8042 |
| `fhir` | API hospitals use to exchange health data (FHIR is the HL7 standard) | http://localhost:8080/fhir/metadata |

OpenEMR installs itself on first start, which can take 3 to 5 minutes. Follow along with `docker compose logs -f openemr` and press Ctrl+C to stop watching.

**Fill it with a fictional hospital:**

```bash
sh seed/seed.sh
```

This creates Harbor Point General Hospital: 250 synthetic patients with visits, diagnoses, vitals, prescriptions and allergies in the FHIR API, 80 imaging studies in the PACS, and the same patients in OpenEMR. It takes about 15 seconds. Read `seed/generate.py` to see how a realistic-looking dataset is built from a few name lists and a fixed random seed. Notice what it never needed: a password or a token. Writing patient records with no login is itself a finding (row 8 in the README checklist). `seed/make_dicom.py` builds each X-ray file byte by byte, which is a good look at what a DICOM file actually contains: an image plus the patient's name, ID and birth date.

**Why ports start with `127.0.0.1`:** binding to localhost means only your Mac can reach these deliberately vulnerable apps, not anyone else on your Wi-Fi. That's network segmentation in one line, and it's how you keep a vulnerable lab from becoming a real risk.

**Check one thing:** the compose file uses `orthancteam/orthanc:latest`. Look up the current release tag on Docker Hub and pin it, e.g. `orthancteam/orthanc:25.x.x`. Pinning means your lab is the same every time you rebuild it. That's change control, which is Security+ objective 1.3.

**Confirm the misconfiguration:**

```bash
curl -s http://localhost:8042/system
```

If JSON comes back with no password asked, the PACS has no authentication. Anyone on the network could read patient images. That breaks HIPAA 164.312(a)(1), access control.

---

## Lesson 2: asset inventory with nmap

HIPAA's risk analysis, 164.308(a)(1)(ii)(A), starts with knowing what you have. You can't protect a system you don't know exists.

```bash
brew install nmap
```

```bash
nmap -sV -p 4242,8042,8080,8081,8443 127.0.0.1 -oN ../reports/inventory.txt
```

- `-sV`: connect to each open port and identify the service and version. Versions matter because they're how you match systems to known CVEs.
- `-p`: only the lab's ports. Scanning narrowly is faster and stays in scope.
- `-oN`: save normal output to a file. That file is your evidence.

Read `reports/inventory.txt`. Here is what each line means, and what nmap gets wrong:

| Port | nmap says | What it actually is |
| --- | --- | --- |
| 4242 | `vrml-multi-use?` | **DICOM**, the PACS's imaging protocol. The `?` means nmap is guessing from its list of common port numbers. |
| 8042 | `fs-agent?` | **The PACS web interface** (Orthanc). The fingerprint gives it away: a `307` redirect to `ui/app/`. |
| 8080 | `http Apache Tomcat` | **The FHIR API** (HAPI FHIR runs on Tomcat) |
| 8081 | `http Apache httpd` | **The EHR** (OpenEMR) over plain HTTP |
| 8443 | `ssl/http Apache httpd` | **The EHR** over HTTPS |

**Lesson: a `?` after a service name means unconfirmed.** The scanner returned data but couldn't match it. An analyst verifies.

The 4242 fingerprint begins with `\x07\0\0\0\0\x04`. In DICOM, message type `0x07` is an A-ABORT: the PACS hung up on nmap's probe because it wasn't speaking DICOM. To confirm, use nmap's protocol-specific script:

```bash
nmap --script dicom-ping -p 4242 127.0.0.1
```

You should see `DICOM Service Provider discovered!` and `Any AET is accepted (Insecure)`. That's two findings:
- **Unencrypted DICOM:** images and patient details cross the network in the clear. 164.312(e)(1) transmission security.
- **Any AET accepted:** an AET (Application Entity Title) is a DICOM device's name. The PACS accepts any name, so any device on the network can send or pull images. 164.312(a)(1) access control.

**Did the inventory miss anything?** The lab also runs Floci's cloud API on 4566 and its console on 4500. A real inventory includes every system that touches ePHI, cloud included. Re-run with all seven ports:

```bash
nmap -sV -p 4242,4500,4566,8042,8080,8081,8443 127.0.0.1 -oN ../reports/inventory.txt
```

Then check items 5 and 6 in `docs/CHECKLIST.md`. They go with this lesson.

---

## Lesson 3: vulnerability scan with Nuclei

Nuclei sends requests described in YAML **templates**. Each template checks one thing: a CVE, a default login, an exposed panel, a weak TLS setting.

```bash
brew install nuclei
```

```bash
nuclei -ut
```

This downloads the latest community templates. They're updated constantly as new CVEs appear.

```bash
nuclei -l lab/targets.txt -jsonl -o reports/nuclei.jsonl
```

- `-l`: a file listing the targets, one per line
- `-jsonl`: JSON Lines output, one finding per line, which is easy for programs to read
- `-o`: where to save the results

Only ever point Nuclei at systems you own or are authorised to test. Some templates send real exploit attempts.

**Inspect one finding** (an important step):

```bash
head -1 reports/nuclei.jsonl | python3 -m json.tool
```

Compare the field names you see (`template-id`, `matched-at`, `info.severity`, `info.tags`, `info.classification.cwe-id`) with the `nucleiLine` struct at the top of `matrix/findings.go`. If any name differs in your Nuclei version, change the `json:"..."` tag in the struct to match. This is how you work with any tool's output: look at real data before trusting your parser.

---

## Lesson 4: web app scan with OWASP ZAP

ZAP is a proxy that sits between a browser and a web app. The **baseline** scan:
1. crawls the site
2. runs a **passive** scan, which only reads responses (headers, cookies, forms) and never attacks

That makes baseline safe to run.

```bash
cd lab && docker compose --profile scan run --rm zap
```

- `--profile scan`: the `zap` service only runs when you ask for this profile
- `run --rm`: run it once and delete the container afterwards

Its exit code tells you the outcome: 0 means clean, 1 means at least one FAIL, 2 means warnings only. The `-I` flag in the compose file stops warnings failing the run. The JSON report lands in `reports/zap-openemr.json`.

An **active** scan (`zap-full-scan.py`) does send attacks, such as SQL injection and XSS payloads. It's fine here because you own the lab. Try it after you've read what it does.

---

## Lesson 5: build the compliance matrix (Go)

```bash
cd matrix
```

```bash
go test
```

```bash
go run . -nuclei ../reports/nuclei.jsonl -zap ../reports/zap-openemr.json -cloud ../reports/cloud.jsonl
```

Leave off `-cloud` until you reach Lesson 7.

```bash
open ../reports/matrix.html
```

Read the code in this order:
1. `main.go`: the steps, top to bottom. Load the rules, load the scans, build the matrix, write the reports.
2. `findings.go`: turns two different scanner formats into one `Finding` type. Look at how `json:"..."` tags map JSON keys to struct fields.
3. `matrix.go`, `buildMatrix`: the core logic.
   - Each finding's CWEs and tags are looked up in `mapping.csv`.
   - Each control's status is decided by a `switch`.
4. `matrix_test.go`: what "correct" means. The last test proves that text from a scanned site can't inject a script into your report. That's output encoding, the main defence against XSS.

How to read the matrix:
- **Not met:** a scanner found a problem above "info" severity mapped to this control.
- **No issues found:** the scanners checked, and found nothing. That's not the same as compliant.
- **Needs manual review:** no scanner can test this (locks, policies, backups). Add evidence to `manual.csv`.

### Exercises

1. Add evidence for 164.312(b), audit controls, to `manual.csv`. Check whether OpenEMR's audit log is on (Administration > Globals > Logging), and record what you found.
2. Find a finding in the "didn't map" table, look up its CWE at cwe.mitre.org, and add a row to `mapping.csv`.
3. Add a `-min-severity` flag to `main.go` so `low` findings can be ignored. Hint: copy how `-nuclei` is defined, then use `severityRank` in `buildMatrix`.

---

## Lesson 6: fix, re-scan, prove it

Finding problems is half of the job. Proving they're fixed is the other half.

**1. Turn on PACS authentication.** In `lab/docker-compose.yml`, change the `pacs` environment to:

```yaml
      ORTHANC__AUTHENTICATION_ENABLED: "true"
      ORTHANC__REGISTERED_USERS: '{"radiology": "use-a-long-random-password"}'
```

**2. Restart only that service:**

```bash
cd lab && docker compose up -d pacs
```

**3. Check it now asks for a login.** You should get `401 Unauthorized`:

```bash
curl -i http://localhost:8042/system
```

**4. Re-run Nuclei and the matrix** (Lessons 3 and 5). The Orthanc finding should be gone.

Did `164.312(a)(1)` flip to met? Probably not: OpenEMR's default `admin` / `pass` login is still there. **One control can fail for several reasons, and it stays "Not met" until every one is fixed.** To fix that one:
1. Change `OE_PASS` in the compose file.
2. Run `docker compose down -v`. This deletes the old install, because the admin password is only set on first install.
3. Run `docker compose up -d`, then re-scan.

Save the before and after `matrix.html` files. That before/after comparison is what you show in interviews.

---

## Lesson 7: the hospital's cloud, with Floci

Harbor Point sends nightly backups to AWS. Floci emulates that AWS account on your Mac at `localhost:4566`: real API calls, no bill, no real AWS keys.

**1. Build the account with its mistakes:**

```bash
cd lab && sh cloud/setup.sh
```

Read `cloud/setup.sh` while it runs. Each numbered step is a mistake real teams make:
- Block Public Access switched off "to share one file with a vendor"
- a public bucket policy
- versioning never enabled
- a key that's never rotated
- a service account with `Action: *`
- an admin with no MFA
- no CloudTrail trail

Floci keeps everything in memory, so re-run this after restarting the `floci` container. It's safe to run twice.

**2. Point your terminal at Floci:**

```bash
export AWS_ENDPOINT_URL=http://localhost:4566 AWS_ACCESS_KEY_ID=test AWS_SECRET_ACCESS_KEY=test AWS_DEFAULT_REGION=us-east-1
```

`AWS_ENDPOINT_URL` is what keeps every `aws` command on your Mac instead of real Amazon. It applies to this terminal window only.

**3. Look around like an attacker who found the bucket name:**

```bash
aws s3api get-bucket-policy-status --bucket harbor-point-backups
```

Look for `"IsPublic": true`.

```bash
curl -s http://localhost:4566/harbor-point-backups/nightly/2026-12-01/harbor-point-export.ndjson | head -3
```

That's an anonymous download: `curl` sends no AWS credentials at all, and you get the patient export anyway. Real breaches of this exact shape happen every year.

**4. Look like a defender:**

```bash
aws iam get-user-policy --user-name backup-svc --policy-name do-everything
```

`"Action": "*"` means this account can do anything in the account, including deleting every backup. The principle of least privilege says it should only be able to write to one bucket.

```bash
aws cloudtrail lookup-events --max-results 5 --query 'Events[].EventName'
```

You'll see the calls you just made. That's the 90-day event history. But `aws cloudtrail describe-trails` returns an empty list, so nothing is kept long-term. HIPAA expects audit records you can examine later (164.312(b)).

**5. Open the web console** at http://localhost:4500. Under Storage, open `harbor-point-backups`: Versioning says Disabled. Under Identity you'll see `backup-svc` and `it-admin`. The console doesn't show inline policies, which is a reminder that a console is not an audit; the CLI is.

**6. Run the cloud audit and add it to the matrix:**

```bash
sh cloud/check.sh
```

```bash
cd ../matrix && go run . -nuclei ../reports/nuclei.jsonl -zap ../reports/zap-openemr.json -cloud ../reports/cloud.jsonl
```

Three controls that were "Needs manual review" now have evidence: backups, encryption at rest and audit controls. Read `check.sh` too. It's the same idea as a commercial CSPM tool (cloud security posture management), just smaller.

**7. Fix one and prove it:**

```bash
aws s3api put-bucket-versioning --bucket harbor-point-backups --versioning-configuration Status=Enabled
```

```bash
sh ../lab/cloud/check.sh
```

The versioning finding is gone. 164.308(a)(7)(ii)(A) still shows Not met only if something else maps to it. Try fixing the public access next:
- `aws s3api delete-bucket-policy --bucket harbor-point-backups`
- then `aws s3api put-public-access-block` (look up its options)
- then repeat the anonymous `curl` and expect `403`
