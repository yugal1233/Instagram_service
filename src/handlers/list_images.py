"""GET /images — list images, filtered by user_id and/or tag.

At least one of user_id or tag is required. Both → query by user, filter by tag.
"""
import logging

from ..lib import repository, responses
from ..lib.validation import ValidationError, validate_list_params

log = logging.getLogger(__name__)
log.setLevel(logging.INFO)


def handler(event, context):
    try:
        params = validate_list_params(event.get("queryStringParameters") or {})
    except ValidationError as e:
        return responses.bad_request(str(e))

    try:
        if params["user_id"] and params["tag"]:
            result = repository.list_by_user_and_tag(
                params["user_id"], params["tag"], params["limit"], params["next_token"]
            )
        elif params["user_id"]:
            result = repository.list_by_user(
                params["user_id"], params["limit"], params["next_token"]
            )
        else:
            result = repository.list_by_tag(
                params["tag"], params["limit"], params["next_token"]
            )
    except Exception:
        log.exception("List query failed")
        return responses.server_error("Failed to list images")

    visible = [_to_summary(i) for i in result["items"] if i.get("status") == "UPLOADED"]

    return responses.ok({
        "items": visible,
        "next_token": result["next_token"],
        "count": len(visible),
    })


def _to_summary(item: dict) -> dict:
    tags = item.get("tags")
    if isinstance(tags, set):
        tags = sorted(tags)
    elif tags is None:
        tags = []
    return {
        "image_id": item["image_id"],
        "user_id": item["user_id"],
        "filename": item.get("filename"),
        "content_type": item.get("content_type"),
        "tags": [t for t in tags if t != "_untagged"],
        "caption": item.get("caption", ""),
        "size_bytes": item.get("size_bytes"),
        "uploaded_at": item.get("uploaded_at"),
    }
