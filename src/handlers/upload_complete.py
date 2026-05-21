"""POST /images/{image_id}/complete — finalize after client PUT.

Verifies the object exists in S3, then marks status UPLOADED and records
the actual size.
"""
import logging

from ..lib import repository, storage, responses

log = logging.getLogger(__name__)
log.setLevel(logging.INFO)


def handler(event, context):
    image_id = (event.get("pathParameters") or {}).get("image_id")
    if not image_id:
        return responses.bad_request("image_id path parameter is required")

    item = repository.get(image_id)
    if not item:
        return responses.not_found(f"image_id {image_id} not found")

    head = storage.head_object(item["s3_key"])
    if head is None:
        return responses.bad_request(
            "Object not yet uploaded to S3. PUT to the presigned URL first.",
            image_id=image_id,
        )

    size = int(head.get("ContentLength", 0))
    try:
        updated = repository.mark_uploaded(image_id, size)
    except Exception:
        log.exception("Failed to mark uploaded for %s", image_id)
        return responses.server_error("Failed to finalize upload")

    return responses.ok({
        "image_id": image_id,
        "status": updated["status"],
        "size_bytes": size,
    })
