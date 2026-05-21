"""Tests for GET /images — listing with filters."""
import json
import time

import boto3

from tests.conftest import BUCKET


def _seed(user_id: str, tags, filename="a.jpg", content_type="image/jpeg"):
    """Helper that runs init → put → complete to fully seed one image."""
    from src.handlers import upload_init, upload_complete
    from src.lib import repository

    res = upload_init.handler(
        {
            "httpMethod": "POST",
            "body": json.dumps({
                "user_id": user_id,
                "filename": filename,
                "content_type": content_type,
                "tags": tags,
            }),
        },
        None,
    )
    image_id = json.loads(res["body"])["image_id"]
    item = repository.get(image_id)

    s3 = boto3.client("s3", region_name="us-east-1")
    s3.put_object(Bucket=BUCKET, Key=item["s3_key"], Body=b"x")

    upload_complete.handler({"pathParameters": {"image_id": image_id}}, None)
    # Slight sleep so uploaded_at values differ deterministically.
    time.sleep(1.01)
    return image_id


def test_requires_a_filter(aws):
    from src.handlers import list_images

    res = list_images.handler({"queryStringParameters": {}}, None)
    assert res["statusCode"] == 400
    assert "filter" in json.loads(res["body"])["error"].lower()


def test_list_by_user_returns_only_that_user(aws):
    from src.handlers import list_images

    _seed("yugal", ["beach"])
    _seed("yugal", ["food"])
    _seed("alice", ["beach"])

    res = list_images.handler(
        {"queryStringParameters": {"user_id": "yugal"}}, None
    )
    body = json.loads(res["body"])
    assert res["statusCode"] == 200
    assert body["count"] == 2
    assert all(i["user_id"] == "yugal" for i in body["items"])


def test_list_by_tag_returns_only_matching_tag(aws):
    from src.handlers import list_images

    _seed("yugal", ["beach"])
    _seed("alice", ["beach"])
    _seed("bob", ["food"])

    res = list_images.handler({"queryStringParameters": {"tag": "beach"}}, None)
    body = json.loads(res["body"])
    assert res["statusCode"] == 200
    assert body["count"] == 2
    assert all("beach" in i["tags"] for i in body["items"])


def test_list_by_user_and_tag(aws):
    from src.handlers import list_images

    _seed("yugal", ["beach", "travel"])
    _seed("yugal", ["food"])
    _seed("alice", ["beach"])

    res = list_images.handler(
        {"queryStringParameters": {"user_id": "yugal", "tag": "beach"}}, None
    )
    body = json.loads(res["body"])
    assert res["statusCode"] == 200
    assert body["count"] == 1
    assert body["items"][0]["user_id"] == "yugal"
    assert "beach" in body["items"][0]["tags"]


def test_list_excludes_pending_uploads(aws):
    """A PENDING image (init without complete) must not appear in listings."""
    from src.handlers import upload_init, list_images

    # Seed one finished image
    _seed("yugal", ["beach"])

    # And init a second without completing
    upload_init.handler(
        {
            "httpMethod": "POST",
            "body": json.dumps({
                "user_id": "yugal",
                "filename": "pending.jpg",
                "content_type": "image/jpeg",
                "tags": ["beach"],
            }),
        },
        None,
    )

    res = list_images.handler(
        {"queryStringParameters": {"user_id": "yugal"}}, None
    )
    body = json.loads(res["body"])
    # Only the completed one
    assert body["count"] == 1


def test_list_respects_limit(aws):
    from src.handlers import list_images

    for _ in range(3):
        _seed("yugal", ["beach"])

    res = list_images.handler(
        {"queryStringParameters": {"user_id": "yugal", "limit": "2"}}, None
    )
    body = json.loads(res["body"])
    assert body["count"] == 2
    assert body["next_token"] is not None


def test_list_rejects_invalid_limit(aws):
    from src.handlers import list_images

    res = list_images.handler(
        {"queryStringParameters": {"user_id": "yugal", "limit": "500"}}, None
    )
    assert res["statusCode"] == 400


def test_list_orders_newest_first(aws):
    from src.handlers import list_images

    _seed("yugal", ["a"])
    _seed("yugal", ["a"])
    third = _seed("yugal", ["a"])  # most recent

    res = list_images.handler(
        {"queryStringParameters": {"user_id": "yugal"}}, None
    )
    body = json.loads(res["body"])
    assert body["items"][0]["image_id"] == third
