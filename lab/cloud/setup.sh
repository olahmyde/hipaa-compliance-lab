#!/bin/sh
# Build Harbor Point's AWS account in Floci, with the mistakes real teams make.
#
# usage (from the lab folder, with the lab running):  sh cloud/setup.sh
#
# Floci keeps data in memory, so re-run this after restarting the floci container.
# Re-running is safe: every step checks or tolerates what already exists.
set -e

# Point the AWS CLI at Floci instead of Amazon. "test" keys are Floci's fake credentials.
export AWS_ENDPOINT_URL=http://localhost:4566
export AWS_ACCESS_KEY_ID=test AWS_SECRET_ACCESS_KEY=test AWS_DEFAULT_REGION=us-east-1 AWS_PAGER=""

BACKUPS=harbor-point-backups
ARCHIVE=harbor-point-audit-archive
tmp=$(mktemp -d)

echo "1. Backup bucket, made public"
aws s3api create-bucket --bucket "$BACKUPS" >/dev/null 2>&1 || true
# New buckets block public access by default. Someone switched that off "to share one file with a vendor"...
aws s3api delete-public-access-block --bucket "$BACKUPS"
# ...and added a policy letting anyone on the internet ("Principal": "*") download any object.
aws s3api put-bucket-policy --bucket "$BACKUPS" --policy "{
  \"Version\": \"2012-10-17\",
  \"Statement\": [{\"Sid\": \"VendorShare\", \"Effect\": \"Allow\", \"Principal\": \"*\",
                  \"Action\": \"s3:GetObject\", \"Resource\": \"arn:aws:s3:::$BACKUPS/*\"}]}"
# Versioning was never turned on, so ransomware or a mistake can overwrite or delete the backups for good.

echo "2. Last night's backup: a bulk export of every (synthetic) patient record"
# NDJSON, one record per line: the format of a FHIR bulk export.
if ! python3 "$(dirname "$0")/../seed/generate.py" --export "$tmp/harbor-point-export.ndjson"; then
  echo '{"resourceType":"Bundle","note":"FHIR API was not running; placeholder backup"}' > "$tmp/harbor-point-export.ndjson"
fi
aws s3 cp "$tmp/harbor-point-export.ndjson" "s3://$BACKUPS/nightly/2026-12-01/harbor-point-export.ndjson" --content-type "text/plain; charset=utf-8" --quiet

echo "3. Audit archive bucket, set up correctly (for contrast)"
aws s3api create-bucket --bucket "$ARCHIVE" >/dev/null 2>&1 || true
aws s3api put-bucket-versioning --bucket "$ARCHIVE" --versioning-configuration Status=Enabled
# Block Public Access stays on (the default), and nothing is shared.

echo "4. Encryption key for PHI, never rotated"
if ! aws kms list-aliases --query "Aliases[?AliasName=='alias/harbor-point-phi'].AliasName" --output text | grep -q phi; then
  key=$(aws kms create-key --description "Harbor Point PHI encryption key" --query KeyMetadata.KeyId --output text)
  aws kms create-alias --alias-name alias/harbor-point-phi --target-key-id "$key"
fi
# Automatic key rotation is off by default and nobody turned it on.

echo "5. Backup service account with full admin rights"
aws iam create-user --user-name backup-svc >/dev/null 2>&1 || true
# It only needs to write to one bucket, but it can do anything ("Action": "*" on "Resource": "*").
aws iam put-user-policy --user-name backup-svc --policy-name do-everything --policy-document \
  '{"Version":"2012-10-17","Statement":[{"Effect":"Allow","Action":"*","Resource":"*"}]}'
if [ "$(aws iam list-access-keys --user-name backup-svc --query 'length(AccessKeyMetadata)' --output text)" = "0" ]; then
  aws iam create-access-key --user-name backup-svc >/dev/null   # a long-lived key, typically pasted into a script
fi

echo "6. IT admin with console access and no MFA"
aws iam create-user --user-name it-admin >/dev/null 2>&1 || true
aws iam create-login-profile --user-name it-admin --password 'Harbor-Point-2026!' >/dev/null 2>&1 || true
# Full admin rights through AWS's own managed policy. Combined with a password and no MFA,
# one phished password gives an attacker the whole account.
aws iam attach-user-policy --user-name it-admin --policy-arn arn:aws:iam::aws:policy/AdministratorAccess

echo "7. CloudTrail: no trail created"
# AWS keeps 90 days of event history on its own, but without a trail nothing is retained after that.
# HIPAA expects audit records you can examine, and policies kept for six years.

rm -rf "$tmp"
echo "Done. Web console: http://localhost:4500   Check it: sh cloud/check.sh"
