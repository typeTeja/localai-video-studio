from pathlib import Path
from typing import Optional

import boto3
from botocore.client import Config

from .config import S3_ACCESS_KEY, S3_BUCKET, S3_ENDPOINT, S3_SECRET_KEY, S3_VERIFY_SSL


def s3_enabled() -> bool:
    return bool(S3_ENDPOINT and S3_ACCESS_KEY and S3_SECRET_KEY and S3_BUCKET)


def _client():
    return boto3.client(
        "s3",
        endpoint_url=S3_ENDPOINT,
        aws_access_key_id=S3_ACCESS_KEY,
        aws_secret_access_key=S3_SECRET_KEY,
        region_name="us-east-1",
        verify=S3_VERIFY_SSL,
        config=Config(signature_version="s3v4", s3={"addressing_style": "path"}),
    )


def s3_ping() -> bool:
    if not s3_enabled():
        return False
    try:
        _client().head_bucket(Bucket=S3_BUCKET)
        return True
    except Exception:
        return False


def upload_file(local_path: Path, key: str, content_type: Optional[str] = None) -> Optional[str]:
    """Upload a local file to S3 under the given key prefix."""
    if not s3_enabled() or not local_path.exists():
        return None
    extra = {"ContentType": content_type} if content_type else {}
    _client().upload_file(str(local_path), S3_BUCKET, key, ExtraArgs=extra)
    return key


def delete_key(key: str):
    if not s3_enabled():
        return
    try:
        _client().delete_object(Bucket=S3_BUCKET, Key=key)
    except Exception:
        pass


def delete_prefix(prefix: str):
    if not s3_enabled():
        return
    try:
        c = _client()
        resp = c.list_objects_v2(Bucket=S3_BUCKET, Prefix=prefix)
        objs = [{"Key": o["Key"]} for o in resp.get("Contents", [])]
        if objs:
            c.delete_objects(Bucket=S3_BUCKET, Delete={"Objects": objs})
    except Exception:
        pass
