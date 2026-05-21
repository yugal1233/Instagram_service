"""Tests for POST /images — upload initiation."""
import json

import pytest


def _event(body, method="POST"):
    return {"httpMethod": method, "body": json.dumps(body) if body else None}


def test_returns_201_with_image_id_and_url(aws):
    from src.handlers import upload_init

    res = upload_init.handler(
        _event({
            "user_id": "yugal",
            "filename": "beach.jpg",
            "content_type": "image/jpeg",
            "tags": ["beach", "travel"],
            "caption": "Goa trip",
        }),
        None,
    )
    assert res["statusCode"] == 201
    body = json.loads(res["body"])
    assert "image_id" in body
    assert body["upload_url"].startswith("https://")
    assert "image-service-images" in body["upload_url"]
    assert f"{body['image_id']}.jpg" in body["upload_url"]


def test_persists_pending_record(aws):
    from src.handlers import upload_init
    from src.lib import repository

    res = upload_init.handler(
        _event({
            "user_id": "yugal",
            "filename": "a.png",
            "content_type": "image/png",
            "tags": ["x"],
        }),
        None,
    )
    image_id = json.loads(res["body"])["image_id"]
    item = repository.get(image_id)
    assert item is not None
    assert item["status"] == "PENDING"
    assert item["user_id"] == "yugal"
    assert item["filename"] == "a.png"
    assert item["s3_key"].endswith(".png")
    assert item["tag"] == "x"


def test_rejects_invalid_content_type(aws):
    from src.handlers import upload_init

    res = upload_init.handler(
        _event({
            "user_id": "yugal",
            "filename": "doc.pdf",
            "content_type": "application/pdf",
        }),
        None,
    )
    assert res["statusCode"] == 400
    assert "content_type" in json.loads(res["body"])["error"]


def test_rejects_missing_user_id(aws):
    from src.handlers import upload_init

    res = upload_init.handler(
        _event({"filename": "a.jpg", "content_type": "image/jpeg"}),
        None,
    )
    assert res["statusCode"] == 400


def test_rejects_invalid_user_id(aws):
    from src.handlers import upload_init

    res = upload_init.handler(
        _event({
            "user_id": "bad user!",  # space + bang
            "filename": "a.jpg",
            "content_type": "image/jpeg",
        }),
        None,
    )
    assert res["statusCode"] == 400


def test_rejects_invalid_json(aws):
    from src.handlers import upload_init

    res = upload_init.handler({"httpMethod": "POST", "body": "not-json{"}, None)
    assert res["statusCode"] == 400


def test_rejects_too_many_tags(aws):
    from src.handlers import upload_init

    res = upload_init.handler(
        _event({
            "user_id": "yugal",
            "filename": "a.jpg",
            "content_type": "image/jpeg",
            "tags": [f"t{i}" for i in range(25)],
        }),
        None,
    )
    assert res["statusCode"] == 400


def test_handles_empty_tags(aws):
    from src.handlers import upload_init
    from src.lib import repository

    res = upload_init.handler(
        _event({
            "user_id": "yugal",
            "filename": "a.jpg",
            "content_type": "image/jpeg",
            "tags": [],
        }),
        None,
    )
    assert res["statusCode"] == 201
    image_id = json.loads(res["body"])["image_id"]
    item = repository.get(image_id)
    # Should still have a tag (sentinel) so the GSI works
    assert item["tag"] == "_untagged"
