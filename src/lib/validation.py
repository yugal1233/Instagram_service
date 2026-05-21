"""Input validation."""
import os
import re

ALLOWED_CONTENT_TYPES = {
    "image/jpeg",
    "image/jpg",
    "image/png",
    "image/gif",
    "image/webp",
}

EXTENSION_MAP = {
    "image/jpeg": "jpg",
    "image/jpg": "jpg",
    "image/png": "png",
    "image/gif": "gif",
    "image/webp": "webp",
}

USER_ID_RE = re.compile(r"^[a-zA-Z0-9_\-]{1,64}$")
TAG_RE = re.compile(r"^[a-zA-Z0-9_\-]{1,32}$")


class ValidationError(Exception):
    pass


def validate_upload_payload(payload: dict) -> dict:
    """Validate & normalize the upload-init payload. Returns the cleaned dict."""
    if not isinstance(payload, dict):
        raise ValidationError("Request body must be a JSON object")

    user_id = payload.get("user_id")
    if not user_id or not isinstance(user_id, str) or not USER_ID_RE.match(user_id):
        raise ValidationError(
            "user_id is required: alphanumeric/underscore/hyphen, max 64 chars"
        )

    filename = payload.get("filename")
    if not filename or not isinstance(filename, str) or len(filename) > 255:
        raise ValidationError("filename is required (max 255 chars)")

    content_type = payload.get("content_type")
    if content_type not in ALLOWED_CONTENT_TYPES:
        raise ValidationError(
            f"content_type must be one of {sorted(ALLOWED_CONTENT_TYPES)}"
        )

    tags = payload.get("tags", [])
    if not isinstance(tags, list):
        raise ValidationError("tags must be a list of strings")
    if len(tags) > 20:
        raise ValidationError("max 20 tags")
    for t in tags:
        if not isinstance(t, str) or not TAG_RE.match(t):
            raise ValidationError(
                f"invalid tag {t!r}: alphanumeric/underscore/hyphen, max 32 chars"
            )

    caption = payload.get("caption", "")
    if not isinstance(caption, str) or len(caption) > 2000:
        raise ValidationError("caption must be a string, max 2000 chars")

    return {
        "user_id": user_id,
        "filename": filename,
        "content_type": content_type,
        "tags": tags,
        "caption": caption,
    }


def validate_list_params(params: dict) -> dict:
    """Validate query-string params for list-images."""
    params = params or {}
    user_id = params.get("user_id")
    tag = params.get("tag")

    if not user_id and not tag:
        raise ValidationError("At least one filter required: user_id or tag")

    if user_id and not USER_ID_RE.match(user_id):
        raise ValidationError("invalid user_id")
    if tag and not TAG_RE.match(tag):
        raise ValidationError("invalid tag")

    try:
        limit = int(params.get("limit", 20))
    except (TypeError, ValueError):
        raise ValidationError("limit must be an integer")
    if limit < 1 or limit > 100:
        raise ValidationError("limit must be between 1 and 100")

    return {
        "user_id": user_id,
        "tag": tag,
        "limit": limit,
        "next_token": params.get("next_token"),
    }


def extension_for(content_type: str) -> str:
    return EXTENSION_MAP.get(content_type, "bin")
