from __future__ import annotations
import os, logging
import boto3
from botocore.exceptions import ClientError

logger = logging.getLogger(__name__)


def _client():
    endpoint = os.getenv("B2_ENDPOINT", "s3.eu-central-003.backblazeb2.com").strip()
    return boto3.client(
        "s3",
        endpoint_url=f"https://{endpoint}",
        aws_access_key_id=os.getenv("B2_KEY_ID"),
        aws_secret_access_key=os.getenv("B2_APP_KEY"),
        region_name=endpoint.split(".")[1] if "." in endpoint else "eu-central-003",
    )


def upload_file(local_path: str, key: str, folder: str = "temp/") -> str | None:
    bucket = os.getenv("B2_BUCKET", "saddiest-media")
    full_key = f"{folder}{key}".replace("//", "/")
    try:
        _client().upload_file(local_path, bucket, full_key)
        logger.info("b2 uploaded: %s", full_key)
        return full_key
    except Exception as e:
        logger.warning("b2 upload failed: %s", e)
        return None


def presigned_url(key: str, expiry: int = 86400 * 3) -> str | None:
    bucket = os.getenv("B2_BUCKET", "saddiest-media")
    try:
        return _client().generate_presigned_url(
            "get_object",
            Params={"Bucket": bucket, "Key": key},
            ExpiresIn=expiry,
        )
    except Exception as e:
        logger.warning("b2 presign failed: %s", e)
        return None


def delete_file(key: str) -> bool:
    bucket = os.getenv("B2_BUCKET", "saddiest-media")
    try:
        _client().delete_object(Bucket=bucket, Key=key)
        return True
    except ClientError as e:
        logger.warning("b2 delete failed: %s", e)
        return False


def cleanup_folder(folder: str = "temp/", max_age_hours: int = 72) -> int:
    import time
    bucket = os.getenv("B2_BUCKET", "saddiest-media")
    cutoff = time.time() - max_age_hours * 3600
    removed = 0
    try:
        resp = _client().list_objects_v2(Bucket=bucket, Prefix=folder)
        for obj in resp.get("Contents", []):
            if obj["LastModified"].timestamp() < cutoff:
                delete_file(obj["Key"])
                removed += 1
    except Exception as e:
        logger.warning("b2 cleanup failed: %s", e)
    return removed
