"""POST /images — initiate upload.

Returns a presigned S3 URL the client uses to PUT the bytes directly.
We persist a PENDING record in DynamoDB; client calls /complete after upload.
"""
import json
import logging
import uuid
from datetime import datetime, timezone

from ..lib import repository, storage, responses
from ..lib.validation import (
    ValidationError,
    extension_for,
    validate_upload_payload,
)

log = logging.getLogger(__name__)
log.setLevel(logging.INFO)


def handler(event, context):
    try:
        body = json.loads(event.get("body") or "{}")
    except json.JSONDecodeError:
        return responses.bad_request("Invalid JSON body")

    try:
        clean = validate_upload_payload(body)
    except ValidationError as e:
        return responses.bad_request(str(e))

    image_id = str(uuid.uuid4())
    ext = extension_for(clean["content_type"])
    s3_key = storage.build_s3_key(clean["user_id"], image_id, ext)
    now = datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")

    primary_tag = clean["tags"][0] if clean["tags"] else "_untagged"

    item = {
        "image_id": image_id,
        "user_id": clean["user_id"],
        "filename": clean["filename"],
        "content_type": clean["content_type"],
        "tag": primary_tag,
        "tags": set(clean["tags"]) if clean["tags"] else {"_untagged"},
        "caption": clean["caption"],
        "s3_key": s3_key,
        "uploaded_at": now,
        "status": "PENDING",
    }

    try:
        repository.put_pending(item)
    except Exception:
        log.exception("Failed to persist PENDING record")
        return responses.server_error("Failed to initiate upload")

    try:
        upload_url = storage.presigned_upload_url(s3_key, clean["content_type"])
    except Exception:
        log.exception("Failed to presign upload URL")
        # Roll back the PENDING record so we don't leak orphans.
        try:
            repository.delete(image_id)
        except Exception:
            log.exception("Rollback of PENDING record failed for %s", image_id)
        return responses.server_error("Failed to create upload URL")

    return responses.created({
        "image_id": image_id,
        "upload_url": upload_url,
        "expires_in": int(__import__("os").environ.get("PRESIGN_TTL_SECONDS", "900")),
        "next_step": f"After PUT to upload_url, POST /images/{image_id}/complete",
    })
