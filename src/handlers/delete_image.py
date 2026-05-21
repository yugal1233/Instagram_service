"""DELETE /images/{image_id} — remove from S3 and DynamoDB.

Idempotent: deleting an already-gone image returns 204.
"""
import logging

from ..lib import repository, storage, responses

log = logging.getLogger(__name__)
log.setLevel(logging.INFO)


def handler(event, context):
    image_id = (event.get("pathParameters") or {}).get("image_id")
    if not image_id:
        return responses.bad_request("image_id path parameter is required")

    deleted = repository.delete(image_id)
    if deleted is None:
        return responses.no_content()

    try:
        storage.delete_object(deleted["s3_key"])
    except Exception:
        log.exception(
            "S3 delete failed for key %s (image_id %s) — possible orphan",
            deleted.get("s3_key"),
            image_id,
        )

    return responses.no_content()
