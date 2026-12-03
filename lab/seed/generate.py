"""Generate Harbor Point General Hospital's synthetic patient population and load it into the lab.

usage (from the lab folder, with the lab running):
  python3 seed/generate.py                     # 250 patients, 80 imaging studies
  python3 seed/generate.py --patients 500 --studies 150
  python3 seed/generate.py --export out.ndjson  # dump the FHIR records (used by cloud/setup.sh)

Every person, record, address, phone number and email here is made up. Phone numbers use
555-0100 to 555-0199, which are reserved for fiction. The random seed is fixed, so every
run produces the same hospital.

Where the data goes:
  FHIR API  (http://localhost:8080/fhir)  staff, patients, visits, diagnoses, vitals, prescriptions, allergies
  PACS      (http://localhost:8042)        imaging studies (DICOM)
  OpenEMR   (ehr-db container)             the same patients' demographics
None of these ask for a password, which is the point of the lab.
"""
import argparse
import json
import random
import subprocess
import sys
import urllib.request
from datetime import date, timedelta

import make_dicom

FHIR = "http://localhost:8080/fhir"
PACS = "http://localhost:8042"

FIRST_F = ["Maya", "Priya", "Grace", "Aisha", "Sofia", "Hannah", "Mei", "Fatima", "Olivia", "Amara", "Lucia",
           "Chloe", "Nadia", "Rosa", "Emily", "Zainab", "Leah", "Ines", "Keiko", "Abena", "Clara", "Yasmin",
           "Elena", "Tamar", "Ngozi", "Ruth", "Marisol", "Ava", "Linh", "Esther"]
FIRST_M = ["Daniel", "Luis", "Samuel", "Omar", "James", "Kwame", "Wei", "Mateo", "Ethan", "Ravi", "Tomas",
           "Noah", "Ibrahim", "David", "Hiroshi", "Marcus", "Andre", "Felix", "Arjun", "Elijah", "Diego",
           "Chinedu", "Lucas", "Isaac", "Pavel", "Malik", "Henry", "Jonah", "Minh", "Victor"]
LAST = ["Thornton", "Okafor", "Raman", "Herrera", "Whitfield", "Lindqvist", "Nakamura", "Adeyemi", "Kowalski",
        "Delgado", "Brennan", "Haddad", "Osei", "Fitzgerald", "Moreau", "Chen", "Patel", "Novak", "Mensah",
        "Castillo", "Reyes", "Ivanova", "Byrne", "Achebe", "Tanaka", "Silva", "Abernathy", "Kaur", "Larsen",
        "Mbeki", "Duarte", "Fischer", "Quinlan", "Hossain", "Petrov", "Alvarez", "Sato", "Nwosu", "Holloway",
        "Marchetti", "O'Connell", "Bauer", "Asante", "Rahman", "Vasquez", "Lund", "Kim", "Ferreira", "Doyle",
        "Yilmaz"]
STREETS = ["Harbor St", "Lighthouse Rd", "Wharf Ave", "Gull Ln", "Tidewater Dr", "Anchor Way", "Beacon Hill Rd",
           "Sailmaker Ct", "Driftwood Ln", "Pier View Ave", "Saltmarsh Rd", "Compass Ct"]

STAFF = [  # (family, given, role, specialty)
    ("Ortiz", "Elena", "Physician", "Internal Medicine"), ("Brooks", "Nathan", "Physician", "Family Medicine"),
    ("Iyer", "Kavya", "Physician", "Cardiology"), ("Mensah", "Kofi", "Physician", "Emergency Medicine"),
    ("Larsen", "Ingrid", "Physician", "Endocrinology"), ("Duval", "Remy", "Physician", "Pulmonology"),
    ("Cho", "Grace", "Physician", "Psychiatry"), ("Abara", "Uche", "Physician", "Orthopedics"),
    ("Whitlock", "Sarah", "Physician", "Obstetrics and Gynecology"), ("Haddad", "Karim", "Physician", "Neurology"),
    ("Reyes", "Ana", "Nurse Practitioner", "Family Medicine"), ("Quinn", "Declan", "Nurse Practitioner", "Emergency Medicine"),
    ("Sato", "Yuki", "Nurse Practitioner", "Cardiology"), ("Boateng", "Ama", "Registered Nurse", "Inpatient"),
    ("Petrova", "Daria", "Registered Nurse", "Emergency"), ("Gallagher", "Liam", "Registered Nurse", "Inpatient"),
    ("Nair", "Rohan", "Radiologist", "Diagnostic Radiology"), ("Foster", "Claire", "Radiologist", "Diagnostic Radiology"),
    ("Tan", "Wei", "Radiologist", "Neuroradiology"), ("Okoye", "Ifeoma", "Pharmacist", "Pharmacy"),
    ("Lindgren", "Erik", "Physician", "General Surgery"), ("Vargas", "Lucia", "Physician", "Pediatrics"),
    ("Morrow", "Ben", "Physician Assistant", "Orthopedics"), ("Adler", "Miriam", "Physician", "Oncology"),
]

# (ICD-10 code, name, medication or None, chance per patient)
CONDITIONS = [
    ("I10", "Essential (primary) hypertension", "Lisinopril 10 mg oral tablet", 0.30),
    ("E78.5", "Hyperlipidemia, unspecified", "Atorvastatin 20 mg oral tablet", 0.25),
    ("E11.9", "Type 2 diabetes mellitus without complications", "Metformin 500 mg oral tablet", 0.15),
    ("E66.9", "Obesity, unspecified", None, 0.15),
    ("J45.909", "Unspecified asthma, uncomplicated", "Albuterol 90 mcg/actuation inhaler", 0.10),
    ("F41.1", "Generalized anxiety disorder", "Sertraline 50 mg oral tablet", 0.10),
    ("K21.9", "Gastro-esophageal reflux disease without esophagitis", "Omeprazole 20 mg oral capsule", 0.10),
    ("G43.909", "Migraine, unspecified", "Sumatriptan 50 mg oral tablet", 0.07),
    ("J44.9", "Chronic obstructive pulmonary disease, unspecified", "Tiotropium 18 mcg inhalation capsule", 0.05),
    ("I48.91", "Unspecified atrial fibrillation", "Apixaban 5 mg oral tablet", 0.04),
]
ALLERGIES = ["Penicillin", "Sulfa drugs", "Peanuts", "Latex", "Shellfish", "Codeine", "Iodinated contrast"]
VISIT_REASONS = ["Annual physical", "Follow-up visit", "Chest pain", "Shortness of breath", "Medication review",
                 "Back pain", "Headache", "Abdominal pain", "Fever and cough", "Fall at home", "Pre-operative assessment"]
VISIT_CLASSES = [("AMB", "ambulatory", 0.75), ("EMER", "emergency", 0.18), ("IMP", "inpatient encounter", 0.07)]

# (modality, description, body part, only for sex or None)
STUDIES = [
    ("CR", "CHEST PA AND LATERAL", "CHEST", None), ("CR", "KNEE 3 VIEWS RIGHT", "KNEE", None),
    ("CT", "CT HEAD WITHOUT CONTRAST", "HEAD", None), ("CT", "CT ABDOMEN PELVIS WITH CONTRAST", "ABDOMEN", None),
    ("CT", "CT CHEST PULMONARY ANGIOGRAM", "CHEST", None), ("MR", "MRI LUMBAR SPINE WITHOUT CONTRAST", "LSPINE", None),
    ("MR", "MRI BRAIN WITH AND WITHOUT CONTRAST", "BRAIN", None), ("US", "US ABDOMEN COMPLETE", "ABDOMEN", None),
    ("US", "US PELVIS TRANSVAGINAL", "PELVIS", "F"), ("MG", "SCREENING MAMMOGRAM BILATERAL", "BREAST", "F"),
]


def pick_weighted(rng, options):
    r, total = rng.random(), 0.0
    for opt in options:
        total += opt[-1]
        if r <= total:
            return opt
    return options[-1]


def day(rng, start, end):
    return start + timedelta(days=rng.randint(0, (end - start).days))


def fhir_request(method, path, body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(FHIR + path, data=data, method=method,
                                 headers={"Content-Type": "application/fhir+json", "Accept": "application/fhir+json"})
    with urllib.request.urlopen(req, timeout=120) as resp:
        return json.load(resp)


def code(system, value, display):
    return {"coding": [{"system": system, "code": value, "display": display}], "text": display}


def vital(pid, n, when, enc, loinc, name, value, unit):
    return {"resourceType": "Observation", "id": f"{pid}-obs-{n}", "status": "final",
            "category": [code("http://terminology.hl7.org/CodeSystem/observation-category", "vital-signs", "Vital Signs")],
            "code": code("http://loinc.org", loinc, name), "subject": {"reference": f"Patient/{pid}"},
            "encounter": {"reference": f"Encounter/{enc}"}, "effectiveDateTime": when,
            "valueQuantity": {"value": value, "unit": unit, "system": "http://unitsofmeasure.org", "code": unit}}


def make_patient(rng, i, staff_ids):
    """One patient and everything about them, as a list of FHIR resources."""
    pid = f"HP-{1000 + i}"
    sex = rng.choice(["female", "male"])
    given = rng.choice(FIRST_F if sex == "female" else FIRST_M)
    family = rng.choice(LAST)
    birth = day(rng, date(1938, 1, 1), date(2022, 12, 31))
    age = (date(2026, 12, 1) - birth).days // 365
    phone = f"555-01{rng.randint(0, 99):02d}"
    email = f"{given.lower()}.{family.lower().replace(chr(39), '')}{i}@example.com"
    street = f"{rng.randint(10, 999)} {rng.choice(STREETS)}"
    pcp = rng.choice(staff_ids[:12])

    patient = {
        "resourceType": "Patient", "id": pid,
        "identifier": [{"system": "urn:harbor-point:mrn", "value": pid}],
        "name": [{"family": family, "given": [given]}], "gender": sex, "birthDate": birth.isoformat(),
        "telecom": [{"system": "phone", "value": phone}, {"system": "email", "value": email}],
        "address": [{"line": [street], "city": "Harbor Point", "state": "MD"}],
        "generalPractitioner": [{"reference": f"Practitioner/{pcp}"}],
        "managingOrganization": {"reference": "Organization/harbor-point"},
    }
    out = [patient]

    # Diagnoses, more likely with age, each with its usual prescription.
    conditions = [c for c in CONDITIONS if rng.random() < c[3] * (0.4 + age / 60)]
    for n, (icd, name, med, _) in enumerate(conditions, 1):
        onset = day(rng, max(birth, date(2010, 1, 1)), date(2026, 6, 30)).isoformat()
        out.append({"resourceType": "Condition", "id": f"{pid}-cond-{n}", "subject": {"reference": f"Patient/{pid}"},
                    "clinicalStatus": code("http://terminology.hl7.org/CodeSystem/condition-clinical", "active", "Active"),
                    "code": code("http://hl7.org/fhir/sid/icd-10-cm", icd, name), "onsetDateTime": onset})
        if med:
            out.append({"resourceType": "MedicationRequest", "id": f"{pid}-med-{n}", "status": "active",
                        "intent": "order", "medicationCodeableConcept": {"text": med},
                        "subject": {"reference": f"Patient/{pid}"}, "authoredOn": onset,
                        "requester": {"reference": f"Practitioner/{pcp}"},
                        "reasonCode": [{"text": name}]})

    if rng.random() < 0.2:
        out.append({"resourceType": "AllergyIntolerance", "id": f"{pid}-allergy-1", "patient": {"reference": f"Patient/{pid}"},
                    "clinicalStatus": code("http://terminology.hl7.org/CodeSystem/allergyintolerance-clinical", "active", "Active"),
                    "code": {"text": rng.choice(ALLERGIES)}})

    # Visits, each with vital signs.
    obs = 0
    for v in range(1, rng.randint(1, 5) + 1):
        cls, cls_name, _ = pick_weighted(rng, VISIT_CLASSES)
        when = day(rng, date(2024, 1, 1), date(2026, 11, 30))
        enc = f"{pid}-enc-{v}"
        doctor = rng.choice(staff_ids[:16])
        out.append({"resourceType": "Encounter", "id": enc, "status": "finished",
                    "class": {"system": "http://terminology.hl7.org/CodeSystem/v3-ActCode", "code": cls, "display": cls_name},
                    "subject": {"reference": f"Patient/{pid}"},
                    "participant": [{"individual": {"reference": f"Practitioner/{doctor}"}}],
                    "period": {"start": f"{when}T{rng.randint(7, 19):02d}:{rng.choice(['00', '15', '30', '45'])}:00Z"},
                    "reasonCode": [{"text": rng.choice(VISIT_REASONS)}],
                    "serviceProvider": {"reference": "Organization/harbor-point"}})
        ts = f"{when}T12:00:00Z"
        hypertensive = any(c[0] == "I10" for c in conditions)
        for loinc, name, value, unit in [
            ("8480-6", "Systolic blood pressure", rng.randint(135, 165) if hypertensive else rng.randint(105, 135), "mm[Hg]"),
            ("8462-4", "Diastolic blood pressure", rng.randint(85, 100) if hypertensive else rng.randint(65, 85), "mm[Hg]"),
            ("8867-4", "Heart rate", rng.randint(58, 104), "/min"),
            ("29463-7", "Body weight", round(rng.uniform(12, 30) if age < 10 else rng.uniform(48, 125), 1), "kg"),
        ]:
            obs += 1
            out.append(vital(pid, obs, ts, enc, loinc, name, value, unit))
        if any(c[0] == "E11.9" for c in conditions):
            obs += 1
            a1c = vital(pid, obs, ts, enc, "4548-4", "Hemoglobin A1c", round(rng.uniform(6.4, 9.8), 1), "%")
            a1c["category"] = [code("http://terminology.hl7.org/CodeSystem/observation-category", "laboratory", "Laboratory")]
            out.append(a1c)

    demographics = {"pid": i, "mrn": pid, "fname": given, "lname": family, "dob": birth.isoformat(),
                    "sex": "Female" if sex == "female" else "Male", "street": street, "phone": phone, "email": email}
    return out, demographics


def load_fhir(rng, count):
    staff_ids = []
    org = {"resourceType": "Organization", "id": "harbor-point", "name": "Harbor Point General Hospital (fictional)",
           "telecom": [{"system": "phone", "value": "555-0100"}],
           "address": [{"line": ["1 Harbor St"], "city": "Harbor Point", "state": "MD"}]}
    entries = [org]
    for n, (family, given, role, specialty) in enumerate(STAFF, 1):
        sid = f"HP-STAFF-{n:03d}"
        staff_ids.append(sid)
        entries.append({"resourceType": "Practitioner", "id": sid, "name": [{"family": family, "given": [given]}],
                        "qualification": [{"code": {"text": f"{role}, {specialty}"}}],
                        "telecom": [{"system": "email", "value": f"{given.lower()}.{family.lower()}@example.com"}]})
    send_bundle(entries)
    print(f"  FHIR   1 organization, {len(STAFF)} staff")

    people, total = [], 0
    for i in range(1, count + 1):
        resources, demo = make_patient(rng, i, staff_ids)
        send_bundle(resources)
        people.append(demo)
        total += len(resources)
        if i % 50 == 0 or i == count:
            print(f"  FHIR   {i} patients loaded ({total} records)")
    return people


def send_bundle(resources):
    """One FHIR transaction: all of these resources are written together, or none are."""
    bundle = {"resourceType": "Bundle", "type": "transaction", "entry": [
        {"resource": r, "request": {"method": "PUT", "url": f"{r['resourceType']}/{r['id']}"}} for r in resources]}
    fhir_request("POST", "", bundle)


def load_pacs(rng, people, studies):
    staff = [s for s in STAFF if s[2] in ("Physician", "Nurse Practitioner")]
    images = 0
    for n in range(1, studies + 1):
        p = rng.choice(people)
        options = [s for s in STUDIES if s[3] in (None, p["sex"][0])]
        modality, desc, body, _ = rng.choice(options)
        doctor = rng.choice(staff)
        study_uid, series_uid = make_dicom.uid(), make_dicom.uid()
        when = day(rng, date(2024, 1, 1), date(2026, 11, 30)).strftime("%Y%m%d")
        for inst in range(1, rng.randint(1, 4) + 1):
            dcm = make_dicom.build(f"{p['lname']}^{p['fname']}", p["mrn"], p["dob"].replace("-", ""), p["sex"][0],
                                   modality, desc, when, study_uid, series_uid, inst, f"HPA{20000 + n}",
                                   f"{doctor[0]}^{doctor[1]}", body, variant=n * 7 + inst)
            req = urllib.request.Request(PACS + "/instances", data=dcm, method="POST",
                                         headers={"Content-Type": "application/dicom"})
            urllib.request.urlopen(req, timeout=60).read()
            images += 1
        if n % 20 == 0 or n == studies:
            print(f"  PACS   {n} studies loaded ({images} images)")


def load_openemr(people):
    """Write the same patients into OpenEMR's database, so the EHR shows them too."""
    q = lambda s: "'" + str(s).replace("\\", "\\\\").replace("'", "''") + "'"
    rows = [f"({p['pid']}, {q(p['mrn'])}, UNHEX(REPLACE(UUID(),'-','')), {q(p['fname'])}, {q(p['lname'])}, "
            f"{q(p['dob'])}, {q(p['sex'])}, {q(p['street'])}, 'Harbor Point', 'MD', {q(p['phone'])}, "
            f"{q(p['email'])}, 'English', NOW(), NOW())" for p in people]
    sql = ("DELETE FROM patient_data WHERE pubpid LIKE 'HP-%';\n"
           "INSERT INTO patient_data (pid, pubpid, uuid, fname, lname, DOB, sex, street, city, state, "
           "phone_home, email, language, date, regdate) VALUES\n" + ",\n".join(rows) + ";\n")
    result = subprocess.run(["docker", "compose", "exec", "-T", "ehr-db", "mariadb", "-uroot", "-proot", "openemr"],
                            input=sql, text=True, capture_output=True)
    if result.returncode != 0:
        print("  OpenEMR  skipped:", result.stderr.strip()[:200])
    else:
        print(f"  OpenEMR  {len(people)} patients")


def export(path):
    """Page through the FHIR API and write every record as one JSON object per line (NDJSON).
    This is the format of a FHIR bulk export, and it's what the "nightly backup" holds."""
    count = 0
    with open(path, "w") as f:
        for kind in ["Patient", "Condition", "MedicationRequest", "AllergyIntolerance"]:
            url = f"{FHIR}/{kind}?_count=200"
            while url:
                with urllib.request.urlopen(url, timeout=120) as resp:
                    page = json.load(resp)
                for entry in page.get("entry", []):
                    f.write(json.dumps(entry["resource"]) + "\n")
                    count += 1
                url = next((link["url"] for link in page.get("link", []) if link["relation"] == "next"), None)
    print(f"  exported {count} records to {path}")


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--patients", type=int, default=250)
    ap.add_argument("--studies", type=int, default=80)
    ap.add_argument("--seed", type=int, default=7, help="change for a different (but still repeatable) hospital")
    ap.add_argument("--export", metavar="FILE", help="only export the FHIR records to an NDJSON file")
    args = ap.parse_args()

    if args.export:
        export(args.export)
        return
    rng = random.Random(args.seed)
    print("Harbor Point General Hospital (fictional)")
    people = load_fhir(rng, args.patients)
    load_pacs(rng, people, args.studies)
    load_openemr(people)
    print("Done. Nothing above needed a password.")


if __name__ == "__main__":
    try:
        main()
    except urllib.error.URLError as e:
        sys.exit(f"Can't reach the lab ({e}). Is it running? cd lab && docker compose up -d")
