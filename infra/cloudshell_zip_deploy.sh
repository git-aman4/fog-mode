#!/usr/bin/env bash
# Zero-local-install fallback: run inside AWS CloudShell after cloning/uploading fog-mode/.
set -euo pipefail

STACK_NAME="${STACK_NAME:-fog-mode}"
REGION="${AWS_REGION:-ap-south-1}"
ALERT_EMAIL="${ALERT_EMAIL:-}"
ALLOWED_ORIGINS="${ALLOWED_ORIGINS:-*}"
FRONTEND_URL="${FRONTEND_URL:-}"
ALLOW_PUBLIC_SUBSCRIBE="${ALLOW_PUBLIC_SUBSCRIBE:-true}"
MAX_PUBLIC_SUBSCRIPTIONS="${MAX_PUBLIC_SUBSCRIPTIONS:-15}"
RAILRADAR_API_KEY="${RAILRADAR_API_KEY:-}"
RAILRADAR_MAX_REQUESTS_PER_DAY="${RAILRADAR_MAX_REQUESTS_PER_DAY:-15}"
ARTIFACT_BUCKET="${ARTIFACT_BUCKET:-fog-mode-artifacts-$(aws sts get-caller-identity --query Account --output text)-${REGION}}"

echo "Using stack=${STACK_NAME}, region=${REGION}, bucket=${ARTIFACT_BUCKET}"
if ! aws s3api head-bucket --bucket "${ARTIFACT_BUCKET}" 2>/dev/null; then
  if [[ "${REGION}" == "us-east-1" ]]; then
    aws s3api create-bucket \
      --bucket "${ARTIFACT_BUCKET}" \
      --region "${REGION}"
  else
    aws s3api create-bucket \
      --bucket "${ARTIFACT_BUCKET}" \
      --region "${REGION}" \
      --create-bucket-configuration LocationConstraint="${REGION}"
  fi
fi

cd "$(dirname "$0")/.."
sam build --template infra/template.yaml --use-container false
# Wrap CommaDelimitedList values safely if multiple origins are passed.
sam deploy \
  --stack-name "${STACK_NAME}" \
  --region "${REGION}" \
  --s3-bucket "${ARTIFACT_BUCKET}" \
  --capabilities CAPABILITY_IAM \
  --no-confirm-changeset \
  --parameter-overrides \
    "AlertEmail=${ALERT_EMAIL}" \
    "AllowedOrigins=${ALLOWED_ORIGINS}" \
    "FrontendUrl=${FRONTEND_URL}" \
    "Environment=prod" \
    "AllowPublicSubscribe=${ALLOW_PUBLIC_SUBSCRIBE}" \
    "MaxPublicSubscriptions=${MAX_PUBLIC_SUBSCRIPTIONS}" \
    "RailRadarApiKey=${RAILRADAR_API_KEY}" \
    "RailRadarMaxRequestsPerDay=${RAILRADAR_MAX_REQUESTS_PER_DAY}"

aws cloudformation describe-stacks \
  --stack-name "${STACK_NAME}" \
  --region "${REGION}" \
  --query "Stacks[0].Outputs" \
  --output table
