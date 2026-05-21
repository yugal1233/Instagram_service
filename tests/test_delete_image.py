"""Tests for DELETE /images/{image_id}."""
import json

import boto3

from tests.conftest import BUCKET


def _seed_completed():
    from src.handlers import upload_init, upload_complete
    from src.lib import repository

    res = upload_init.handler(
        {
            "httpMethod": "POST",
            "body": json.dumps({
                "user_id": "yugal",
                "filename": "a.jpg",
                "content_type": "image/jpeg",
                "tags": ["beach"],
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
    return image_id, item["s3_key"]


def test_deletes_from_dynamodb_and_s3(aws):
    from src.handlers import delete_image
    from src.lib import repository

    image_id, s3_key = _seed_completed()

    res = delete_image.handler(
        {"pathParameters": {"image_id": image_id}}, None
    )
    assert res["statusCode"] == 204
    assert repository.get(image_id) is None

    s3 = boto3.client("s3", region_name="us-east-1")
    objs = s3.list_objects_v2(Bucket=BUCKET).get("Contents", [])
    keys = [o["Key"] for o in objs]
    assert s3_key not in keys


def test_idempotent_on_missing_image(aws):
    from src.handlers import delete_image

    res = delete_image.handler(
        {"pathParameters": {"image_id": "ghost"}}, None
    )
    assert res["statusCode"] == 204


def test_400_when_no_image_id(aws):
    from src.handlers import delete_image

    res = delete_image.handler({"pathParameters": {}}, None)
    assert res["statusCode"] == 400
