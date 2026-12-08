# Findings checklist

Keep this open in another tab while you work. Confirm each planted weakness by hand before trusting any scanner, then tick it off by changing `[ ]` to `[x]` and committing.

Each item says which lesson it goes with. "Any time" means it needs only the running lab.

Start the lab first: `cd lab && docker compose up -d`, then `sh seed/seed.sh`.

## Hospital network

- [x] **1. PACS has no login** (covered in Lesson 1)
  - Check: `curl -s http://localhost:8042/system`, then open http://localhost:8042
  - Expect: server details and the patient list, with no password prompt
  - HIPAA: 164.312(a)(1) access control

- [x] **2. EHR default admin password** (covered in Lesson 1)
  - Check: log in at http://localhost:8081 with `admin` / `pass`
  - Expect: you're in as Administrator
  - HIPAA: 164.312(a)(1) access control, 164.312(d) authentication

- [x] **3. EHR login over plain HTTP** (any time after Lesson 1)
  - Check: run `sudo tcpdump -i lo0 -A port 8081`, then log in from a browser. Ctrl+C stops the capture.
  - Expect: your password in readable text in the capture
  - HIPAA: 164.312(e)(1) transmission security
  - Why: anyone on the network path sees what `tcpdump` shows. `lo0` is the loopback interface, used because the lab only listens on localhost.

- [x] **4. Self-signed certificate on 8443** (any time; Nuclei may also flag it in Lesson 3)
  - Check: `openssl s_client -connect localhost:8443 </dev/null 2>/dev/null | openssl x509 -noout -subject -issuer -dates`
  - Expect: subject and issuer are the same, meaning nobody trusted vouched for the certificate
  - HIPAA: 164.312(e)(1)

- [x] **5. TLS versions and ciphers** (Lesson 2)
  - Check: `nmap --script ssl-enum-ciphers -p 8443 127.0.0.1`
  - Expect: the enabled TLS versions and a grade for each cipher. Anything below TLS 1.2 is a finding.
  - HIPAA: 164.312(e)(1)

- [x] **6. DICOM: unencrypted, and any device accepted** (Lesson 2)
  - Check: `nmap -sV -p 4242 127.0.0.1`, then `nmap --script dicom-ping -p 4242 127.0.0.1`
  - Expect from `-sV`: the port shows as something like `vrml-multi-use?`. nmap's quick scan doesn't recognise DICOM, and the name it prints is just a guess from the port number. The fingerprint begins `\x07\0\0\0\0\x04`; `0x07` is a DICOM A-ABORT message, which is the PACS refusing nmap's non-DICOM probe.
  - Expect from `dicom-ping`: `DICOM Service Provider discovered!` and `Any AET is accepted (Insecure)`
  - Why it matters:
    - Plain DICOM sends images and patient details unencrypted. 164.312(e)(1) transmission security.
    - Any AET (Application Entity Title, a DICOM device's name) is accepted, so any device on the network can send or retrieve images. 164.312(a)(1) access control.
    - Lesson: a scanner's default output can miss what a protocol-specific script finds.

- [x] **7. FHIR API readable with no login** (any time; Nuclei in Lesson 3)
  - Check: `curl -s http://localhost:8080/fhir/Patient`
  - Expect: patient names, birth dates and phone numbers, with no token asked for
  - HIPAA: 164.312(a)(1), 164.312(d)

- [x] **8. FHIR API writable with no login** (Lesson 1: the seed script does exactly this)
  - Check:
    ```bash
    curl -s -o /dev/null -w "%{http_code}\n" -X POST http://localhost:8080/fhir/Patient -H "Content-Type: application/fhir+json" -d '{"resourceType":"Patient","name":[{"family":"Testpatient","given":["Lab"]}]}'
    ```
  - Expect: `201`, meaning anyone can create, and so tamper with, patient records
  - HIPAA: 164.312(c)(1) integrity

- [x] **9. Weak database root password** (any time after Lesson 1)
  - Check: `cd lab && docker compose exec ehr-db mariadb -uroot -proot -e "select user();"`
  - Expect: you're in as root
  - HIPAA: 164.312(a)(1)
  - Why it's lower risk: the database has no port open to your Mac, so only the EHR container can reach it. Network segmentation is acting as a **compensating control**. It's still a finding.

- [x] **10. Weak security headers and session cookie flags** (Lesson 4, ZAP)
  - Check the login page: `curl -sI http://localhost:8081/interface/login/login.php`
  - Then a page after login: `curl -sI "http://localhost:8081/interface/main/main_screen.php?auth=login&site=default"`
  - Expect:
    - The `OpenEMR` session cookie has no `HttpOnly` flag, so JavaScript can read it. ZAP: "Cookie No HttpOnly Flag" (CWE-1004).
    - The login page *does* send `X-Frame-Options: DENY`, but the second page sends neither it nor a CSP. ZAP: "Missing Anti-clickjacking Header" (CWE-1021).
    - Where a `Content-Security-Policy` exists it is weak (`unsafe-inline`, wildcards). ZAP: several "CSP" alerts (CWE-693).
    - No anti-CSRF tokens on some forms. ZAP: "Absence of Anti-CSRF Tokens" (CWE-352).
  - Not a finding: the `Server:` header says only `Apache`, with no version number. Record that you checked it.
  - About `Secure`: cookies lack it because the site runs over plain HTTP. That belongs to item 3, and ZAP only reports it on HTTPS.
  - HIPAA: 164.308(a)(1)(ii)(B) risk management, 164.312(d) authentication, 164.312(c)(1) integrity (CSRF)
  - Lesson: a header can be present on one page and missing on the next. Check more than one page before you write a finding.

## Cloud account (Floci)

Run `cd lab && sh cloud/setup.sh` first, and set the variables from Lesson 7, step 2, in your terminal.

- [x] **11. Backup bucket is public** (Lesson 7)
  - Check: `aws s3api get-bucket-policy-status --bucket harbor-point-backups`
  - Expect: `"IsPublic": true`
  - HIPAA: 164.312(a)(1) access control

- [x] **12. Anyone can download the patient backup** (Lesson 7)
  - Check: `curl -s -o /dev/null -w "%{http_code}\n" http://localhost:4566/harbor-point-backups/nightly/2026-12-01/harbor-point-export.ndjson`
  - Expect: `200`, with no credentials sent
  - HIPAA: 164.312(a)(1). In real life this is a reportable breach under the HITECH Breach Notification Rule.

- [ ] **13. Backups can be overwritten or deleted** (Lesson 7)
  - Check: `aws s3api get-bucket-versioning --bucket harbor-point-backups`
  - Expect: an empty response (versioning was never enabled)
  - HIPAA: 164.308(a)(7)(ii)(A) data backup plan

- [ ] **14. Service account with full admin rights** (Lesson 7)
  - Check: `aws iam get-user-policy --user-name backup-svc --policy-name do-everything`
  - Expect: `"Action": "*"` and `"Resource": "*"`
  - HIPAA: 164.312(a)(1), least privilege

- [ ] **15. Admin console login without MFA** (Lesson 7)
  - Check what it can do: `aws iam list-attached-user-policies --user-name it-admin`
  - Expect: `AdministratorAccess`, AWS's managed policy for full control of the account
  - Then check how it signs in: `aws iam get-login-profile --user-name it-admin`, then `aws iam list-mfa-devices --user-name it-admin`
  - Expect: a login profile (a console password) and an empty `MFADevices` list
  - Why it's high risk: full admin rights, a password login and no MFA together mean one phished password hands over the whole account
  - Tip: list, then get. `list-user-policies` (inline), `list-attached-user-policies` (managed) and `list-groups-for-user` show where a user's permissions come from. `get-user-policy` needs a name you found by listing.
  - HIPAA: 164.312(d) authentication, 164.312(a)(1) access control

- [ ] **16. Encryption key never rotated** (Lesson 7)
  - Check: `aws kms get-key-rotation-status --key-id $(aws kms describe-key --key-id alias/harbor-point-phi --query KeyMetadata.KeyId --output text)`
  - Expect: `"KeyRotationEnabled": false`
  - Why the nested command: this call only accepts a key ID, not an alias. `describe-key` turns the alias into the ID first.
  - HIPAA: 164.312(a)(2)(iv) encryption at rest

- [ ] **17. No audit trail kept** (Lesson 7)
  - Check: `aws cloudtrail describe-trails`
  - Expect: `"trailList": []`
  - HIPAA: 164.312(b) audit controls

## Scanner comparison

After Lessons 3 and 4, go back through the list:

- [ ] Which items did Nuclei catch?
- [ ] Which did ZAP catch?
- [ ] Which did neither catch? Items 3 and 9 are the likely misses. Note why: they need a packet capture or credentials, which scanners don't do by default.
