"""Tests for GET /images/{image_id} — view/download."""
import json

import boto3

from tests.conftest import BUCKET


def _seed_completed(user_id="yugal", tags=("beach",)):
    from src.handlers import upload_init, upload_complete
    from src.lib import repository

    res = upload_init.handler(
        {
            "httpMethod": "POST",
            "body": json.dumps({
                "user_id": user_id,
                "filename": "a.jpg",
                "content_type": "image/jpeg",
                "tags": list(tags),
            }),
        },
        None,
    )
    image_id = json.loads(res["body"])["image_id"]
    item = repository.get(image_id)
    boto3.client("s3", region_name="us-east-1").put_object(
        Bucket=BUCKET, Key=item["s3_key"], Body=b"bytes"
    )
    upload_complete.handler({"pathParameters": {"image_id": image_id}}, None)
    return image_id


def test_returns_metadata_and_download_url(aws):
    from src.handlers import get_image

    image_id = _seed_completed(tags=["beach", "travel"])

    res = get_image.handler({"pathParameters": {"image_id": image_id}}, None)
    assert res["statusCode"] == 200
    body = json.loads(res["body"])
    assert body["image_id"] == image_id
    assert body["user_id"] == "yugal"
    assert set(body["tags"]) == {"beach", "travel"}
    assert body["download_url"].startswith("https://")
    assert "image-service-images" in body["download_url"]


def test_404_for_unknown_image(aws):
    from src.handlers import get_image

    res = get_image.handler(
        {"pathParameters": {"image_id": "no-such-id"}}, None
    )
    assert res["statusCode"] == 404


def test_400_for_pending_image(aws):
    from src.handlers import upload_init, get_image

    res = upload_init.handler(
        {
            "httpMethod": "POST",
            "body": json.dumps({
                "user_id": "yugal",
                "filename": "a.jpg",
                "content_type": "image/jpeg",
                "tags": ["x"],
            }),
        },
        None,
    )
    image_id = json.loads(res["body"])["image_id"]
    # NOT completed
    res = get_image.handler({"pathParameters": {"image_id": image_id}}, None)
    assert res["statusCode"] == 400


def test_400_when_no_image_id(aws):
    from src.handlers import get_image

    res = get_image.handler({"pathParameters": {}}, None)
    assert res["statusCode"] == 400
