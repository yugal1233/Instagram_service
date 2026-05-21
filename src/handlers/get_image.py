"""GET /images/{image_id} — view/download.

Returns metadata plus a presigned S3 URL the client can GET directly.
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

    if item.get("status") != "UPLOADED":
        return responses.bad_request(
            "Image upload not yet completed",
            image_id=image_id,
            status=item.get("status"),
        )

    try:
        download_url = storage.presigned_download_url(item["s3_key"])
    except Exception:
        log.exception("Failed to presign download URL")
        return responses.server_error("Failed to create download URL")

    tags = item.get("tags")
    if isinstance(tags, set):
        tags = sorted(tags)
    elif tags is None:
        tags = []

    return responses.ok({
        "image_id": item["image_id"],
        "user_id": item["user_id"],
        "filename": item.get("filename"),
        "content_type": item.get("content_type"),
        "tags": [t for t in tags if t != "_untagged"],
        "caption": item.get("caption", ""),
        "size_bytes": item.get("size_bytes"),
        "uploaded_at": item.get("uploaded_at"),
        "download_url": download_url,
    })
