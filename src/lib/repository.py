"""
DynamoDB access for image metadata.
"""
import base64
import json
from typing import Optional

from boto3.dynamodb.conditions import Key

from .aws import dynamodb_resource, TABLE

def _encode_token(last_key: Optional[dict]) -> Optional[str]:
    if not last_key:
        return None
    return base64.urlsafe_b64encode(json.dumps(last_key).encode()).decode()


def _decode_token(token: Optional[str]) -> Optional[dict]:
    if not token:
        return None
    try:
        return json.loads(base64.urlsafe_b64decode(token.encode()).decode())
    except Exception:
        return None

def _table():
    return dynamodb_resource().Table(TABLE)


def put_pending(item: dict) -> None:
    """Insert a PENDING record. Fails if image_id already exists (shouldn't with UUIDs)."""
    _table().put_item(
        Item=item,
        ConditionExpression="attribute_not_exists(image_id)",
    )


def mark_uploaded(image_id: str, size_bytes: int) -> dict:
    """Flip status PENDING → UPLOADED and record the actual size from S3."""
    res = _table().update_item(
        Key={"image_id": image_id},
        UpdateExpression="SET #s = :uploaded, size_bytes = :sz",
        ConditionExpression="attribute_exists(image_id)",
        ExpressionAttributeNames={"#s": "status"},
        ExpressionAttributeValues={":uploaded": "UPLOADED", ":sz": size_bytes},
        ReturnValues="ALL_NEW",
    )
    return res["Attributes"]


def get(image_id: str) -> Optional[dict]:
    res = _table().get_item(Key={"image_id": image_id})
    return res.get("Item")


def delete(image_id: str) -> Optional[dict]:
    res = _table().delete_item(Key={"image_id": image_id}, ReturnValues="ALL_OLD")
    attrs = res.get("Attributes")
    return attrs if attrs else None   # normalize {} → None


def list_by_user(user_id: str, limit: int, next_token: Optional[str] = None) -> dict:
    return _query_gsi(
        index_name="user-uploaded-index",
        key_condition=Key("user_id").eq(user_id),
        limit=limit,
        next_token=next_token,
    )


def list_by_tag(tag: str, limit: int, next_token: Optional[str] = None) -> dict:
    return _query_gsi(
        index_name="tag-uploaded-index",
        key_condition=Key("tag").eq(tag),
        limit=limit,
        next_token=next_token,
    )


def list_by_user_and_tag(
    user_id: str, tag: str, limit: int, next_token: Optional[str] = None) -> dict:
    """Query by user, filter by tag in the tags set.

    Filter is applied post-query, so we may need multiple page fetches to
    fill `limit`. For simplicity here we do one round-trip and let the
    client paginate if needed.
    """
    kwargs = {
        "IndexName": "user-uploaded-index",
        "KeyConditionExpression": Key("user_id").eq(user_id),
        "FilterExpression": "contains(tags, :t)",
        "ExpressionAttributeValues": {":t": tag},
        "ScanIndexForward": False,
        "Limit": limit,
    }
    start = _decode_token(next_token)
    if start:
        kwargs["ExclusiveStartKey"] = start
    res = _table().query(**kwargs)
    return {
        "items": res.get("Items", []),
        "next_token": _encode_token(res.get("LastEvaluatedKey")),
    }


def _query_gsi(index_name: str, key_condition, limit: int, next_token: Optional[str]):
    kwargs = {
        "IndexName": index_name,
        "KeyConditionExpression": key_condition,
        "ScanIndexForward": False,  # newest first
        "Limit": limit,
    }
    start = _decode_token(next_token)
    if start:
        kwargs["ExclusiveStartKey"] = start
    res = _table().query(**kwargs)
    return {
        "items": res.get("Items", []),
        "next_token": _encode_token(res.get("LastEvaluatedKey")),
    }
