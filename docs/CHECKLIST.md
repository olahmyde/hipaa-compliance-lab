# Findings checklist

Keep this open in another tab while you work. Confirm each planted weakness by hand before trusting any scanner, then tick it off by changing `[ ]` to `[x]` and committing.

For each one, record in `docs/findings-log.md`:
- how you verified it
- whether a scanner also caught it (true positive), flagged something that wasn't real (false positive), or missed it (false negative)
- the risk
- the fix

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

- [ ] **3. EHR login over plain HTTP**
  - Check: run `sudo tcpdump -i lo0 -A port 8081`, then log in from a browser. Ctrl+C stops the capture.
  - Expect: your password in readable text in the capture
  - HIPAA: 164.312(e)(1) transmission security
  - Why: anyone on the network path sees what `tcpdump` shows. `lo0` is the loopback interface, used because the lab only listens on localhost.

- [ ] **4. Self-signed certificate on 8443**
  - Check: `openssl s_client -connect localhost:8443 </dev/null 2>/dev/null | openssl x509 -noout -subject -issuer -dates`
  - Expect: subject and issuer are the same, meaning nobody trusted vouched for the certificate
  - HIPAA: 164.312(e)(1)

- [ ] **5. TLS versions and ciphers**
  - Check: `nmap --script ssl-enum-ciphers -p 8443 127.0.0.1`
  - Expect: the enabled TLS versions and a grade for each cipher. Anything below TLS 1.2 is a finding.
  - HIPAA: 164.312(e)(1)

- [ ] **6. DICOM unencrypted**
  - Check: `nmap -sV -p 4242 127.0.0.1`
  - Expect: a DICOM service, with nothing mentioning TLS
  - HIPAA: 164.312(e)(1)

- [ ] **7. FHIR API readable with no login**
  - Check: `curl -s http://localhost:8080/fhir/Patient`
  - Expect: patient names, birth dates and phone numbers, with no token asked for
  - HIPAA: 164.312(a)(1), 164.312(d)

- [ ] **8. FHIR API writable with no login**
  - Check:
    ```bash
    curl -s -o /dev/null -w "%{http_code}\n" -X POST http://localhost:8080/fhir/Patient -H "Content-Type: application/fhir+json" -d '{"resourceType":"Patient","name":[{"family":"Testpatient","given":["Lab"]}]}'
    ```
  - Expect: `201`, meaning anyone can create, and so tamper with, patient records
  - HIPAA: 164.312(c)(1) integrity

- [ ] **9. Weak database root password**
  - Check: `cd lab && docker compose exec ehr-db mariadb -uroot -proot -e "select user();"`
  - Expect: you're in as root
  - HIPAA: 164.312(a)(1)
  - Why it's lower risk: the database has no port open to your Mac, so only the EHR container can reach it. Network segmentation is acting as a **compensating control**. It's still a finding.

- [ ] **10. Missing security headers, cookie flags, version leak**
  - Check: `curl -sI http://localhost:8081/interface/login/login.php`
  - Expect: no `X-Frame-Options` or `Content-Security-Policy` header, cookies without `Secure` or `HttpOnly`, and a `Server:` header revealing a version
  - HIPAA: 164.308(a)(1)(ii)(B) risk management, 164.312(d)

## Cloud account (Floci)

Run `cd lab && sh cloud/setup.sh` first, and set the variables from Lesson 7, step 2, in your terminal.

- [ ] **11. Backup bucket is public**
  - Check: `aws s3api get-bucket-policy-status --bucket harbor-point-backups`
  - Expect: `"IsPublic": true`
  - HIPAA: 164.312(a)(1) access control

- [ ] **12. Anyone can download the patient backup**
  - Check: `curl -s -o /dev/null -w "%{http_code}\n" http://localhost:4566/harbor-point-backups/nightly/2026-12-01/harbor-point-export.ndjson`
  - Expect: `200`, with no credentials sent
  - HIPAA: 164.312(a)(1). In real life this is a reportable breach under the HITECH Breach Notification Rule.

- [ ] **13. Backups can be overwritten or deleted**
  - Check: `aws s3api get-bucket-versioning --bucket harbor-point-backups`
  - Expect: an empty response (versioning was never enabled)
  - HIPAA: 164.308(a)(7)(ii)(A) data backup plan

- [ ] **14. Service account with full admin rights**
  - Check: `aws iam get-user-policy --user-name backup-svc --policy-name do-everything`
  - Expect: `"Action": "*"` and `"Resource": "*"`
  - HIPAA: 164.312(a)(1), least privilege

- [ ] **15. Admin console login without MFA**
  - Check: `aws iam list-mfa-devices --user-name it-admin`
  - Expect: an empty `MFADevices` list
  - HIPAA: 164.312(d) authentication

- [ ] **16. Encryption key never rotated**
  - Check: `aws kms get-key-rotation-status --key-id $(aws kms describe-key --key-id alias/harbor-point-phi --query KeyMetadata.KeyId --output text)`
  - Expect: `"KeyRotationEnabled": false`
  - Why the nested command: this call only accepts a key ID, not an alias. `describe-key` turns the alias into the ID first.
  - HIPAA: 164.312(a)(2)(iv) encryption at rest

- [ ] **17. No audit trail kept**
  - Check: `aws cloudtrail describe-trails`
  - Expect: `"trailList": []`
  - HIPAA: 164.312(b) audit controls

## Scanner comparison

After Lessons 3 and 4, go back through the list:

- [ ] Which items did Nuclei catch?
- [ ] Which did ZAP catch?
- [ ] Which did neither catch? Items 3 and 9 are the likely misses. Note why: they need a packet capture or credentials, which scanners don't do by default.
