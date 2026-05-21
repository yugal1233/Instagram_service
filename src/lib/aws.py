"""AWS client factory.

When running under LocalStack, all clients are pointed at the LocalStack
endpoint via the AWS_ENDPOINT_URL env var. In production (real AWS), this
env var is unset and boto3 uses default endpoints.
"""
import os
import boto3


def _client_kwargs():
    kwargs = {"region_name": os.environ.get("AWS_REGION", "us-east-1")}
    endpoint = os.environ.get("AWS_ENDPOINT_URL")
    if endpoint:
        kwargs["endpoint_url"] = endpoint
    return kwargs


def s3_client():
    return boto3.client("s3", **_client_kwargs())


def dynamodb_resource():
    return boto3.resource("dynamodb", **_client_kwargs())


def dynamodb_client():
    return boto3.client("dynamodb", **_client_kwargs())


BUCKET = os.environ.get("IMAGE_BUCKET", "image-service-images")
TABLE = os.environ.get("IMAGE_TABLE", "images")
PRESIGN_TTL_SECONDS = int(os.environ.get("PRESIGN_TTL_SECONDS", "900"))
