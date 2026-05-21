# Image Service (Instagram-like)

A scalable, serverless image upload & metadata service built on AWS primitives, runnable entirely against **LocalStack** for local development.

## Architecture

```
                    ┌─────────────────┐
   Client ────────▶ │   API Gateway   │
                    └────────┬────────┘
                             │
                    ┌────────▼────────┐
                    │     Lambda      │  (Python 3.11)
                    │   (handlers)    │
                    └────┬────────┬───┘
                         │        │
              metadata   │        │  presigned URLs
                ┌────────▼──┐  ┌──▼──────────┐
                │ DynamoDB  │  │      S3     │
                │  images   │  │ image bytes │
                └───────────┘  └─────────────┘
```

**Why this design scales:**
- Lambda **never proxies image bytes**. Clients `PUT` directly to S3 via presigned URLs and `GET` directly from S3 the same way. Lambda only signs URLs and persists metadata — so a 50 MB image upload costs the Lambda a few hundred ms regardless of image size.
- DynamoDB is partitioned by `user_id` (hot users distribute well via random `image_id` sort keys).
- Two GSIs power the list filters without scans: `user-uploaded-index` (by user, sorted by time) and `tag-uploaded-index` (by tag, sorted by time).
- Stateless Lambdas scale horizontally; concurrent uploads from many users are independent.

## Data Model

### S3
- Bucket: `image-service-images`
- Key: `{user_id}/{image_id}.{ext}`

### DynamoDB — table `images`
| Attribute      | Type | Notes                                    |
|----------------|------|------------------------------------------|
| `image_id`     | S    | Partition key (UUID)                     |
| `user_id`      | S    | GSI PK (`user-uploaded-index`)           |
| `uploaded_at`  | S    | ISO 8601; sort key on both GSIs          |
| `tag`          | S    | GSI PK (`tag-uploaded-index`); primary tag for filtering |
| `tags`         | SS   | All tags (set)                           |
| `filename`     | S    | Original filename                        |
| `content_type` | S    | e.g. `image/jpeg`                        |
| `size_bytes`   | N    | Set after upload completes               |
| `s3_key`       | S    | S3 object key                            |
| `status`       | S    | `PENDING` → `UPLOADED`                   |
| `caption`      | S    | Optional                                 |

The two-step upload flow (`PENDING` → presign → client uploads → `UPLOADED`) avoids ever streaming bytes through Lambda.

## APIs

Base URL when running locally: `http://localhost:4566/restapis/{api_id}/dev/_user_request_`

### `POST /images` — Initiate upload
Returns a presigned S3 URL that the client uses to `PUT` the image bytes.

**Request:**
```json
{
  "user_id": "yugal",
  "filename": "beach.jpg",
  "content_type": "image/jpeg",
  "tags": ["travel", "beach"],
  "caption": "Goa trip"
}
```

**Response (201):**
```json
{
  "image_id": "5f3a...",
  "upload_url": "http://localhost:4566/image-service-images/yugal/5f3a....jpg?...",
  "expires_in": 900
}
```

**Then the client must:**
```bash
curl -X PUT --upload-file beach.jpg "<upload_url>"
curl -X POST .../images/{image_id}/complete   # marks UPLOADED & records size
```

### `POST /images/{image_id}/complete` — Finalize upload
Verifies the object exists in S3, marks status `UPLOADED`, records `size_bytes`.

### `GET /images` — List with filters
Query params (at least one required):
- `user_id` — list a user's images (uses `user-uploaded-index` GSI)
- `tag` — list images with a tag (uses `tag-uploaded-index` GSI)
- `limit` — max results (default 20, max 100)
- `next_token` — pagination cursor

**Examples:**
```
GET /images?user_id=yugal&limit=10
GET /images?tag=beach
GET /images?user_id=yugal&tag=beach
```

### `GET /images/{image_id}` — View/download
Returns metadata + presigned download URL.

**Response:**
```json
{
  "image_id": "5f3a...",
  "user_id": "yugal",
  "filename": "beach.jpg",
  "tags": ["travel", "beach"],
  "uploaded_at": "2026-05-21T10:00:00Z",
  "download_url": "http://localhost:4566/image-service-images/yugal/5f3a....jpg?..."
}
```

### `DELETE /images/{image_id}` — Delete
Removes the S3 object and the DynamoDB record. Idempotent.

## Running locally

```bash
# 1. Start LocalStack
docker compose up -d

# 2. Provision S3 bucket, DynamoDB table, deploy Lambdas + API Gateway
./infra/deploy.sh

# 3. The script prints an API ID; export it
export API_ID=<printed>
export BASE=http://localhost:4566/restapis/$API_ID/dev/_user_request_

# 4. Try it
curl -X POST $BASE/images \
  -H 'Content-Type: application/json' \
  -d '{"user_id":"yugal","filename":"a.jpg","content_type":"image/jpeg","tags":["beach"]}'
```

See [`docs/USAGE.md`](docs/USAGE.md) for the full end-to-end walkthrough.

## Tests

```bash
pip install -r requirements-dev.txt
pytest -v
```

Tests use `moto` to mock AWS — no LocalStack required for unit tests.

## Project layout

```
.
├── README.md
├── docker-compose.yml
├── requirements.txt
├── requirements-dev.txt
├── infra/
│   ├── deploy.sh           # provisions everything in LocalStack
│   └── teardown.sh
├── src/
│   ├── handlers/           # one handler per route
│   │   ├── upload_init.py
│   │   ├── upload_complete.py
│   │   ├── list_images.py
│   │   ├── get_image.py
│   │   └── delete_image.py
│   └── lib/
│       ├── aws.py          # boto3 client factory (LocalStack-aware)
│       ├── repository.py   # DynamoDB access
│       ├── storage.py      # S3 access (presigning)
│       ├── responses.py    # Lambda response helpers
│       └── validation.py   # input validation
├── tests/
│   ├── conftest.py
│   ├── test_upload_init.py
│   ├── test_upload_complete.py
│   ├── test_list_images.py
│   ├── test_get_image.py
│   ├── test_delete_image.py
│   └── test_repository.py
└── docs/
    └── USAGE.md
```
