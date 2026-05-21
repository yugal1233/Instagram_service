"""S3 storage layer. Lambda only signs URLs — it never streams bytes."""
from .aws import s3_client, BUCKET, PRESIGN_TTL_SECONDS


def build_s3_key(user_id: str, image_id: str, extension: str) -> str:
    """Partition objects by user for easy lifecycle policies later."""
    return f"{user_id}/{image_id}.{extension}"


def presigned_upload_url(s3_key: str, content_type: str) -> str:
    """Pre-sign a PUT for direct client→S3 upload."""
    return s3_client().generate_presigned_url(
        ClientMethod="put_object",
        Params={
            "Bucket": BUCKET,
            "Key": s3_key,
            "ContentType": content_type,
        },
        ExpiresIn=PRESIGN_TTL_SECONDS,
        HttpMethod="PUT",
    )


def presigned_download_url(s3_key: str) -> str:
    """Pre-sign a GET for direct client←S3 download."""
    return s3_client().generate_presigned_url(
        ClientMethod="get_object",
        Params={"Bucket": BUCKET, "Key": s3_key},
        ExpiresIn=PRESIGN_TTL_SECONDS,
        HttpMethod="GET",
    )


def head_object(s3_key: str):
    """Return object metadata, or None if not present."""
    try:
        return s3_client().head_object(Bucket=BUCKET, Key=s3_key)
    except s3_client().exceptions.ClientError as e:
        code = e.response.get("Error", {}).get("Code")
        if code in ("404", "NoSuchKey", "NotFound"):
            return None
        raise


def delete_object(s3_key: str) -> None:
    """Delete is idempotent in S3 — no error if the key doesn't exist."""
    s3_client().delete_object(Bucket=BUCKET, Key=s3_key)
