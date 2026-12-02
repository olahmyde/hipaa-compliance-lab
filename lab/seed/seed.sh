#!/bin/sh
# Fill the lab with a fictional hospital and synthetic patients.
# Every name, date, ID and phone number here is made up. 555-01xx numbers are reserved for fiction.
#
# usage (from the lab folder, with the lab running):  sh seed/seed.sh
#
# Note what this script needs to write patient records: no password, no token.
# That alone is finding #8 in the README.
set -e
FHIR=http://localhost:8080/fhir
PACS=http://localhost:8042
here=$(dirname "$0")

put() { # put <path> <json>: create or replace one FHIR resource with a fixed ID, so re-running is safe
  curl -sf -X PUT "$FHIR/$1" -H "Content-Type: application/fhir+json" -d "$2" -o /dev/null
  echo "  FHIR  $1"
}

echo "Hospital"
put Organization/harbor-point '{"resourceType":"Organization","id":"harbor-point","name":"Harbor Point General Hospital (fictional)","telecom":[{"system":"phone","value":"555-0100"}]}'

echo "Patients"
patient() { # patient <id> <family> <given> <birthDate> <gender> <phone>
  put "Patient/$1" "{\"resourceType\":\"Patient\",\"id\":\"$1\",
    \"identifier\":[{\"system\":\"urn:harbor-point:mrn\",\"value\":\"$1\"}],
    \"name\":[{\"family\":\"$2\",\"given\":[\"$3\"]}],\"birthDate\":\"$4\",\"gender\":\"$5\",
    \"telecom\":[{\"system\":\"phone\",\"value\":\"$6\"}],
    \"address\":[{\"city\":\"Harbor Point\",\"state\":\"MD\"}],
    \"managingOrganization\":{\"reference\":\"Organization/harbor-point\"}}"
}
patient HP-1001 Thornton  Maya    1984-03-12 female 555-0101
patient HP-1002 Okafor    Daniel  1957-11-02 male   555-0102
patient HP-1003 Raman     Priya   1991-07-25 female 555-0103
patient HP-1004 Herrera   Luis    1969-01-30 male   555-0104
patient HP-1005 Whitfield Grace   2003-09-14 female 555-0105
patient HP-1006 Lindqvist Samuel  1946-05-08 male   555-0106

echo "Radiology images"
tmp=$(mktemp -d)
python3 "$here/make_dicom.py" "$tmp/1.dcm" "Thornton^Maya"  HP-1001 19840312 F
python3 "$here/make_dicom.py" "$tmp/2.dcm" "Okafor^Daniel"  HP-1002 19571102 M
python3 "$here/make_dicom.py" "$tmp/3.dcm" "Herrera^Luis"   HP-1004 19690130 M
for f in "$tmp"/*.dcm; do
  curl -sf -X POST "$PACS/instances" --data-binary @"$f" -o /dev/null   # no login needed: finding #1
  echo "  PACS  $(basename "$f")"
done
rm -rf "$tmp"

echo "Done. Browse http://localhost:8042 and http://localhost:8080/fhir/Patient. Neither asks who you are."
