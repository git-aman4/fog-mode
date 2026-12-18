#!/usr/bin/env bash
# Zero-local-install fallback: run inside AWS CloudShell after cloning/uploading fog-mode/.
set -euo pipefail

STACK_NAME="${STACK_NAME:-fog-mode}"
REGION="${AWS_REGION:-ap-south-1}"
ALERT_EMAIL="${ALERT_EMAIL:-}"
ARTIFACT_BUCKET="${ARTIFACT_BUCKET:-fog-mode-artifacts-$(aws sts get-caller-identity --query Account --output text)-${REGION}}"

echo "Using stack=${STACK_NAME}, region=${REGION}, bucket=${ARTIFACT_BUCKET}"
if ! aws s3api head-bucket --bucket "${ARTIFACT_BUCKET}" 2>/dev/null; then
  aws s3api create-bucket \
    --bucket "${ARTIFACT_BUCKET}" \
    --region "${REGION}" \
    --create-bucket-configuration LocationConstraint="${REGION}"
fi

cd "$(dirname "$0")/.."
sam build --template infra/template.yaml --use-container false
sam deploy \
  --stack-name "${STACK_NAME}" \
  --region "${REGION}" \
  --s3-bucket "${ARTIFACT_BUCKET}" \
  --capabilities CAPABILITY_IAM \
  --no-confirm-changeset \
  --parameter-overrides "AlertEmail=${ALERT_EMAIL}" "AllowedOrigins=*" "Environment=prod" "AllowPublicSubscribe=true"

aws cloudformation describe-stacks \
  --stack-name "${STACK_NAME}" \
  --region "${REGION}" \
  --query "Stacks[0].Outputs" \
  --output table
