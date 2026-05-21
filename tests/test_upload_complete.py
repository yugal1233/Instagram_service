"""Tests for POST /images/{id}/complete."""
import json

import boto3

from tests.conftest import BUCKET


def _init_pending(handler_module, **overrides):
    """Helper: kick off an upload and return the image_id."""
    payload = {
        "user_id": "yugal",
        "filename": "a.jpg",
        "content_type": "image/jpeg",
        "tags": ["t1"],
    }
    payload.update(overrides)
    res = handler_module.handler(
        {"httpMethod": "POST", "body": json.dumps(payload)},
        None,
    )
    return json.loads(res["body"])["image_id"]


def _put_object(s3_key: str, body: bytes = b"fake-bytes"):
    s3 = boto3.client("s3", region_name="us-east-1")
    s3.put_object(Bucket=BUCKET, Key=s3_key, Body=body)


def test_completes_after_object_uploaded(aws):
    from src.handlers import upload_init, upload_complete
    from src.lib import repository

    image_id = _init_pending(upload_init)
    item = repository.get(image_id)
    _put_object(item["s3_key"], body=b"x" * 1234)

    res = upload_complete.handler(
        {"pathParameters": {"image_id": image_id}}, None
    )
    assert res["statusCode"] == 200
    body = json.loads(res["body"])
    assert body["status"] == "UPLOADED"
    assert body["size_bytes"] == 1234

    refreshed = repository.get(image_id)
    assert refreshed["status"] == "UPLOADED"
    assert int(refreshed["size_bytes"]) == 1234


def test_400_when_object_not_uploaded_yet(aws):
    from src.handlers import upload_init, upload_complete

    image_id = _init_pending(upload_init)
    res = upload_complete.handler(
        {"pathParameters": {"image_id": image_id}}, None
    )
    assert res["statusCode"] == 400
    assert "not yet uploaded" in json.loads(res["body"])["error"]


def test_404_when_image_id_unknown(aws):
    from src.handlers import upload_complete

    res = upload_complete.handler(
        {"pathParameters": {"image_id": "does-not-exist"}}, None
    )
    assert res["statusCode"] == 404


def test_400_when_no_image_id(aws):
    from src.handlers import upload_complete

    res = upload_complete.handler({"pathParameters": {}}, None)
    assert res["statusCode"] == 400
