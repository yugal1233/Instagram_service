#!/usr/bin/env bash
# Provision the full stack against LocalStack.
#
# Prereqs: docker compose up -d, AWS CLI installed, jq installed.

set -euo pipefail

# --- Config -----------------------------------------------------------------
export AWS_ACCESS_KEY_ID=test
export AWS_SECRET_ACCESS_KEY=test
export AWS_DEFAULT_REGION=us-east-1

ENDPOINT="http://localhost:4566"
BUCKET="image-service-images"
TABLE="images"
ROLE_ARN="arn:aws:iam::000000000000:role/lambda-role"  # LocalStack accepts any role
STAGE="dev"

# Helper: awslocal-style invocation against LocalStack.
aws_l() { aws --endpoint-url="$ENDPOINT" "$@"; }

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

echo "==> Creating S3 bucket"
aws_l s3api create-bucket --bucket "$BUCKET" 2>/dev/null || echo "  (bucket exists)"

echo "==> Creating DynamoDB table with two GSIs"
aws_l dynamodb create-table \
  --table-name "$TABLE" \
  --attribute-definitions \
      AttributeName=image_id,AttributeType=S \
      AttributeName=user_id,AttributeType=S \
      AttributeName=tag,AttributeType=S \
      AttributeName=uploaded_at,AttributeType=S \
  --key-schema AttributeName=image_id,KeyType=HASH \
  --billing-mode PAY_PER_REQUEST \
  --global-secondary-indexes \
      '[
        {
          "IndexName": "user-uploaded-index",
          "KeySchema": [
            {"AttributeName": "user_id",     "KeyType": "HASH"},
            {"AttributeName": "uploaded_at", "KeyType": "RANGE"}
          ],
          "Projection": {"ProjectionType": "ALL"}
        },
        {
          "IndexName": "tag-uploaded-index",
          "KeySchema": [
            {"AttributeName": "tag",         "KeyType": "HASH"},
            {"AttributeName": "uploaded_at", "KeyType": "RANGE"}
          ],
          "Projection": {"ProjectionType": "ALL"}
        }
      ]' \
  >/dev/null 2>&1 || echo "  (table exists)"

aws_l dynamodb wait table-exists --table-name "$TABLE"

# --- Package Lambda ---------------------------------------------------------
echo "==> Packaging Lambda code"
BUILD_DIR="$(mktemp -d)"
cp -r src "$BUILD_DIR/"
# Vendor boto3 isn't strictly needed (provided by Lambda runtime), so we skip
# pip install here. If you add deps, install them into $BUILD_DIR.
ZIP_PATH="$ROOT/lambda.zip"
( cd "$BUILD_DIR" && zip -qr "$ZIP_PATH" . )
rm -rf "$BUILD_DIR"

ENV_VARS="Variables={AWS_ENDPOINT_URL=http://host.docker.internal:4566,IMAGE_BUCKET=$BUCKET,IMAGE_TABLE=$TABLE,PRESIGN_TTL_SECONDS=900}"

create_or_update_lambda() {
  local name="$1" handler="$2"
  if aws_l lambda get-function --function-name "$name" >/dev/null 2>&1; then
    aws_l lambda update-function-code \
        --function-name "$name" --zip-file "fileb://$ZIP_PATH" >/dev/null
  else
    aws_l lambda create-function \
        --function-name "$name" \
        --runtime python3.11 \
        --role "$ROLE_ARN" \
        --handler "$handler" \
        --zip-file "fileb://$ZIP_PATH" \
        --environment "$ENV_VARS" \
        --timeout 15 \
        >/dev/null
  fi
  aws_l lambda wait function-active --function-name "$name"
}

echo "==> Deploying Lambdas"
create_or_update_lambda image-upload-init     src.handlers.upload_init.handler
create_or_update_lambda image-upload-complete src.handlers.upload_complete.handler
create_or_update_lambda image-list            src.handlers.list_images.handler
create_or_update_lambda image-get             src.handlers.get_image.handler
create_or_update_lambda image-delete          src.handlers.delete_image.handler

# --- API Gateway ------------------------------------------------------------
echo "==> Creating REST API"
API_ID="$(aws_l apigateway get-rest-apis --query "items[?name=='image-service'].id | [0]" --output text)"
if [ "$API_ID" = "None" ] || [ -z "$API_ID" ]; then
  API_ID="$(aws_l apigateway create-rest-api --name image-service --query 'id' --output text)"
fi
echo "    api_id = $API_ID"

ROOT_RES="$(aws_l apigateway get-resources --rest-api-id "$API_ID" --query "items[?path=='/'].id | [0]" --output text)"

ensure_resource() {
  # ensure_resource <parent_id> <path_part> → echoes resource id
  local parent="$1" part="$2"
  local existing
  existing="$(aws_l apigateway get-resources --rest-api-id "$API_ID" \
      --query "items[?pathPart=='$part' && parentId=='$parent'].id | [0]" --output text)"
  if [ "$existing" = "None" ] || [ -z "$existing" ]; then
    aws_l apigateway create-resource --rest-api-id "$API_ID" --parent-id "$parent" \
        --path-part "$part" --query 'id' --output text
  else
    echo "$existing"
  fi
}

IMAGES_RES="$(ensure_resource "$ROOT_RES" "images")"
IMAGE_ID_RES="$(ensure_resource "$IMAGES_RES" "{image_id}")"
COMPLETE_RES="$(ensure_resource "$IMAGE_ID_RES" "complete")"

wire_route() {
  # wire_route <resource_id> <method> <lambda_name>
  local res="$1" method="$2" lambda="$3"
  local arn="arn:aws:lambda:us-east-1:000000000000:function:$lambda"
  local uri="arn:aws:apigateway:us-east-1:lambda:path/2015-03-31/functions/$arn/invocations"

  aws_l apigateway put-method --rest-api-id "$API_ID" --resource-id "$res" \
      --http-method "$method" --authorization-type NONE >/dev/null 2>&1 || true
  aws_l apigateway put-integration --rest-api-id "$API_ID" --resource-id "$res" \
      --http-method "$method" --type AWS_PROXY --integration-http-method POST \
      --uri "$uri" >/dev/null
  aws_l lambda add-permission --function-name "$lambda" \
      --statement-id "apigw-$method-$res" \
      --action lambda:InvokeFunction --principal apigateway.amazonaws.com \
      --source-arn "arn:aws:execute-api:us-east-1:000000000000:$API_ID/*/*" \
      >/dev/null 2>&1 || true
}

echo "==> Wiring routes"
wire_route "$IMAGES_RES"     POST   image-upload-init
wire_route "$IMAGES_RES"     GET    image-list
wire_route "$IMAGE_ID_RES"   GET    image-get
wire_route "$IMAGE_ID_RES"   DELETE image-delete
wire_route "$COMPLETE_RES"   POST   image-upload-complete

echo "==> Deploying to stage '$STAGE'"
aws_l apigateway create-deployment --rest-api-id "$API_ID" --stage-name "$STAGE" >/dev/null

cat <<EOF

============================================================
Deployment complete.

API_ID = $API_ID
BASE   = $ENDPOINT/restapis/$API_ID/$STAGE/_user_request_

Try:
  export BASE=$ENDPOINT/restapis/$API_ID/$STAGE/_user_request_
  curl -X POST \$BASE/images \\
    -H 'Content-Type: application/json' \\
    -d '{"user_id":"yugal","filename":"a.jpg","content_type":"image/jpeg","tags":["beach"]}'
============================================================
EOF
