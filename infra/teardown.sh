#!/usr/bin/env bash
# Tear down all resources from LocalStack.
set -euo pipefail

export AWS_ACCESS_KEY_ID=test
export AWS_SECRET_ACCESS_KEY=test
export AWS_DEFAULT_REGION=us-east-1
ENDPOINT="http://localhost:4566"
aws_l() { aws --endpoint-url="$ENDPOINT" "$@"; }

for fn in image-upload-init image-upload-complete image-list image-get image-delete; do
  aws_l lambda delete-function --function-name "$fn" 2>/dev/null || true
done

API_ID="$(aws_l apigateway get-rest-apis --query "items[?name=='image-service'].id | [0]" --output text)"
if [ "$API_ID" != "None" ] && [ -n "$API_ID" ]; then
  aws_l apigateway delete-rest-api --rest-api-id "$API_ID"
fi

aws_l dynamodb delete-table --table-name images 2>/dev/null || true
aws_l s3 rb "s3://image-service-images" --force 2>/dev/null || true

echo "Teardown complete."
