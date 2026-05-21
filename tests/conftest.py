"""Shared pytest fixtures.

We use `moto` to mock AWS so unit tests don't need LocalStack running.
The `aws` fixture spins up an in-process S3 + DynamoDB and pre-creates the
bucket and table with the exact schema the deploy script provisions.
"""
import os
import sys
from pathlib import Path

import boto3
import pytest
from moto import mock_aws

# Make `src` importable
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


BUCKET = "image-service-images"
TABLE = "images"


@pytest.fixture
def aws_env(monkeypatch):
    """Set the env vars boto3 + our code expect, BEFORE clients are built."""
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "test")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "test")
    monkeypatch.setenv("AWS_DEFAULT_REGION", "us-east-1")
    monkeypatch.setenv("AWS_REGION", "us-east-1")
    monkeypatch.setenv("IMAGE_BUCKET", BUCKET)
    monkeypatch.setenv("IMAGE_TABLE", TABLE)
    monkeypatch.setenv("PRESIGN_TTL_SECONDS", "900")
    # Ensure no LocalStack endpoint leaks in
    monkeypatch.delenv("AWS_ENDPOINT_URL", raising=False)


@pytest.fixture
def aws(aws_env):
    """In-process S3 + DynamoDB with the schema pre-provisioned."""
    with mock_aws():
        s3 = boto3.client("s3", region_name="us-east-1")
        s3.create_bucket(Bucket=BUCKET)

        ddb = boto3.client("dynamodb", region_name="us-east-1")
        ddb.create_table(
            TableName=TABLE,
            AttributeDefinitions=[
                {"AttributeName": "image_id", "AttributeType": "S"},
                {"AttributeName": "user_id", "AttributeType": "S"},
                {"AttributeName": "tag", "AttributeType": "S"},
                {"AttributeName": "uploaded_at", "AttributeType": "S"},
            ],
            KeySchema=[{"AttributeName": "image_id", "KeyType": "HASH"}],
            BillingMode="PAY_PER_REQUEST",
            GlobalSecondaryIndexes=[
                {
                    "IndexName": "user-uploaded-index",
                    "KeySchema": [
                        {"AttributeName": "user_id", "KeyType": "HASH"},
                        {"AttributeName": "uploaded_at", "KeyType": "RANGE"},
                    ],
                    "Projection": {"ProjectionType": "ALL"},
                },
                {
                    "IndexName": "tag-uploaded-index",
                    "KeySchema": [
                        {"AttributeName": "tag", "KeyType": "HASH"},
                        {"AttributeName": "uploaded_at", "KeyType": "RANGE"},
                    ],
                    "Projection": {"ProjectionType": "ALL"},
                },
            ],
        )
        ddb.get_waiter("table_exists").wait(TableName=TABLE)
        yield {"s3": s3, "ddb": ddb}
