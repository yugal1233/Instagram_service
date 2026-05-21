# Usage Guide

End-to-end walkthrough of using the image service against LocalStack.

## Setup

```bash
# Start LocalStack
docker compose up -d

# Wait ~10s for LocalStack to be ready, then provision
./infra/deploy.sh
```

The deploy script prints an API ID. Export it:

```bash
export API_ID=$(aws --endpoint-url=http://localhost:4566 apigateway get-rest-apis \
  --query "items[?name=='image-service'].id | [0]" --output text)
export BASE=http://localhost:4566/restapis/$API_ID/dev/_user_request_
echo "BASE = $BASE"
```

## Upload an image (3-step)

### Step 1 — Initiate

```bash
curl -s -X POST $BASE/images \
  -H 'Content-Type: application/json' \
  -d '{
    "user_id": "yugal",
    "filename": "beach.jpg",
    "content_type": "image/jpeg",
    "tags": ["beach", "travel"],
    "caption": "Goa trip"
  }'
```

Response:

```json
{
  "image_id": "5f3a8e91-...",
  "upload_url": "http://localhost:4566/image-service-images/yugal/5f3a8e91-....jpg?X-Amz-...",
  "expires_in": 900,
  "next_step": "After PUT to upload_url, POST /images/5f3a8e91-.../complete"
}
```

Capture the values:

```bash
IMAGE_ID="5f3a8e91-..."
UPLOAD_URL="http://localhost:4566/image-service-images/..."
```

### Step 2 — PUT the bytes directly to S3

```bash
curl -X PUT --upload-file /path/to/beach.jpg \
  -H "Content-Type: image/jpeg" \
  "$UPLOAD_URL"
```

> Important: the `Content-Type` header must match what was sent in step 1, because it's part of the presigned signature.

### Step 3 — Finalize

```bash
curl -s -X POST $BASE/images/$IMAGE_ID/complete
```

Response:

```json
{"image_id": "5f3a8e91-...", "status": "UPLOADED", "size_bytes": 184320}
```

## List images

```bash
# By user
curl -s "$BASE/images?user_id=yugal"

# By tag
curl -s "$BASE/images?tag=beach"

# By user AND tag
curl -s "$BASE/images?user_id=yugal&tag=beach"

# Paginate
curl -s "$BASE/images?user_id=yugal&limit=5"
# → use the returned next_token:
curl -s "$BASE/images?user_id=yugal&limit=5&next_token=eyJpbWFnZV9pZCI6Li4uf..."
```

## View / download

```bash
curl -s "$BASE/images/$IMAGE_ID"
```

Response includes a `download_url`. Fetch the bytes:

```bash
DL=$(curl -s "$BASE/images/$IMAGE_ID" | jq -r '.download_url')
curl -o downloaded.jpg "$DL"
```

## Delete

```bash
curl -X DELETE "$BASE/images/$IMAGE_ID"
# → 204 No Content
```

## Error responses

| Status | When                                        |
|--------|---------------------------------------------|
| 400    | Bad input (missing field, invalid type, no filter on list, etc.) |
| 404    | image_id doesn't exist                      |
| 500    | AWS or unexpected failure                   |

All error responses have shape:
```json
{"error": "human-readable message"}
```

## Inspecting state directly

```bash
# DynamoDB
aws --endpoint-url=http://localhost:4566 dynamodb scan --table-name images

# S3
aws --endpoint-url=http://localhost:4566 s3 ls s3://image-service-images --recursive
```

## Teardown

```bash
./infra/teardown.sh
docker compose down
```

## Running tests

The unit tests don't need LocalStack — they use `moto` to mock AWS in-process:

```bash
pip install -r requirements-dev.txt
pytest -v
pytest --cov=src --cov-report=term-missing   # coverage
```

## Notes on scalability

- **Lambda never proxies image bytes.** A 50 MB upload uses essentially the same Lambda time as a 50 KB one — the client talks to S3 directly via the presigned URL. This is what lets the service handle many concurrent uploads cheaply.
- **DynamoDB partitions by `image_id`** (high cardinality UUID). Even if one user uploads 10k images, write throughput stays even across the keyspace.
- **GSIs avoid Scans.** Both list filters are O(matching items), not O(table).
- **Idempotent delete.** Safe to retry on network failure.
- **Two-step upload with PENDING state.** Prevents partial uploads from appearing in listings; supports cleanup of abandoned uploads via a TTL or scheduled job.
