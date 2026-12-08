#!/bin/sh
# Check Harbor Point's AWS account for the mistakes HIPAA cares about.
# Read-only: it only lists and describes things, plus one anonymous download test.
#
# usage (from the lab folder):  sh cloud/check.sh
# Writes one JSON finding per line to ../reports/cloud.jsonl, for the Go matrix (-cloud flag).
export AWS_ENDPOINT_URL=${AWS_ENDPOINT_URL:-http://localhost:4566}
export AWS_ACCESS_KEY_ID=${AWS_ACCESS_KEY_ID:-test} AWS_SECRET_ACCESS_KEY=${AWS_SECRET_ACCESS_KEY:-test}
export AWS_DEFAULT_REGION=${AWS_DEFAULT_REGION:-us-east-1} AWS_PAGER=""

OUT=${1:-../reports/cloud.jsonl}
mkdir -p "$(dirname "$OUT")"
: > "$OUT"   # start with an empty file

# emit <name> <severity> <location> <tag>: record one finding
emit() {
  printf '{"tool":"cloudcheck","name":"%s","severity":"%s","location":"%s","tags":["%s"]}\n' "$1" "$2" "$3" "$4" >> "$OUT"
  printf '  %-8s %s  (%s)\n' "$2" "$1" "$3"
}

echo "S3 buckets"
for b in $(aws s3api list-buckets --query 'Buckets[].Name' --output text); do
  aws s3api get-public-access-block --bucket "$b" >/dev/null 2>&1 \
    || emit "S3 Block Public Access is turned off" medium "s3://$b" cloud-public

  if [ "$(aws s3api get-bucket-policy-status --bucket "$b" --query PolicyStatus.IsPublic --output text 2>/dev/null)" = "True" ]; then
    emit "S3 bucket policy makes the bucket public" high "s3://$b" cloud-public
    # Prove it: download the first object with no credentials at all.
    key=$(aws s3api list-objects-v2 --bucket "$b" --max-items 1 --query 'Contents[0].Key' --output text 2>/dev/null)
    if [ -n "$key" ] && [ "$key" != "None" ]; then
      code=$(curl -s -o /dev/null -w "%{http_code}" "$AWS_ENDPOINT_URL/$b/$key")
      [ "$code" = "200" ] && emit "Anyone can download objects without credentials" high "$AWS_ENDPOINT_URL/$b/$key" cloud-public
    fi
  fi

  [ "$(aws s3api get-bucket-versioning --bucket "$b" --query Status --output text 2>/dev/null)" = "Enabled" ] \
    || emit "S3 versioning is off: backups can be overwritten or deleted for good" medium "s3://$b" backup

  aws s3api get-bucket-encryption --bucket "$b" >/dev/null 2>&1 \
    || emit "S3 bucket has no default encryption" high "s3://$b" encryption-at-rest

  [ "$(aws s3api get-bucket-logging --bucket "$b" --query LoggingEnabled --output text 2>/dev/null)" = "None" ] \
    && emit "S3 server access logging is off" low "s3://$b" audit-logging
done

echo "KMS keys"
for k in $(aws kms list-keys --query 'Keys[].KeyId' --output text); do
  [ "$(aws kms get-key-rotation-status --key-id "$k" --query KeyRotationEnabled --output text 2>/dev/null)" = "True" ] \
    || emit "KMS key rotation is off" low "kms:$k" key-management
done

echo "IAM users"
for u in $(aws iam list-users --query 'Users[].UserName' --output text); do
  for p in $(aws iam list-user-policies --user-name "$u" --query 'PolicyNames' --output text); do
    wild=$(aws iam get-user-policy --user-name "$u" --policy-name "$p" \
      --query "length(PolicyDocument.Statement[?Effect=='Allow' && Action=='*'])" --output text 2>/dev/null)
    [ "${wild:-0}" != "0" ] && emit "IAM user has full admin rights (Action *)" high "iam:user/$u" least-privilege
  done
  if aws iam get-login-profile --user-name "$u" >/dev/null 2>&1 \
     && [ "$(aws iam list-mfa-devices --user-name "$u" --query 'length(MFADevices)' --output text)" = "0" ]; then
    # An admin without MFA is worse than an ordinary user without MFA, so rate it higher.
    if aws iam list-attached-user-policies --user-name "$u" --query 'AttachedPolicies[].PolicyName' --output text | grep -q AdministratorAccess; then
      emit "Admin user can sign in to the console without MFA" high "iam:user/$u" mfa
    else
      emit "IAM user can sign in to the console without MFA" medium "iam:user/$u" mfa
    fi
  fi
done

echo "CloudTrail"
[ "$(aws cloudtrail describe-trails --query 'length(trailList)' --output text)" = "0" ] \
  && emit "No CloudTrail trail: API activity is not retained" medium "cloudtrail" audit-logging

echo "Wrote $(wc -l < "$OUT" | tr -d ' ') findings to $OUT"
