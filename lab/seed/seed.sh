#!/bin/sh
# Fill the lab with Harbor Point General Hospital's synthetic patient population.
# Every person and record is made up. See seed/generate.py for what gets created.
#
# usage (from the lab folder, with the lab running):  sh seed/seed.sh
# More or fewer:                                       python3 seed/generate.py --patients 500 --studies 150
#
# Notice what loading thousands of patient records needs: no password, no token.
# That alone is finding #8 in docs/CHECKLIST.md.
set -e
python3 "$(dirname "$0")/generate.py" "$@"
echo "Browse http://localhost:8042 (PACS), http://localhost:8080/fhir/Patient (FHIR), http://localhost:8081 (EHR)."
