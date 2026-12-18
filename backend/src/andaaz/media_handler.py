"""Lambda entry point for the Prepare step: raw upload in, work/ files out."""
import json
import os
import re
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from .media import prepare

ID = re.compile(r"[A-Za-z0-9-]{1,64}")
DONE = "prepared.json"
VERSION = "2"  # change this when the files written here change


def run(s3, bucket: str, event: dict) -> dict:
    sub, recipe_id = event["sub"], event["recipeId"]
    if not (ID.fullmatch(sub) and ID.fullmatch(recipe_id)):
        raise ValueError("bad id")
    prefix = f"work/{sub}/{recipe_id}"
    source = f"raw/{sub}/{recipe_id}/source"
    tag = re.sub(r"[^A-Za-z0-9]", "", s3.head_object(Bucket=bucket, Key=source)["ETag"])[:40] + f"-{VERSION}"
    # Warm Lambdas keep /tmp, so clean up after every run.
    with tempfile.TemporaryDirectory() as tmp:
        marker = Path(tmp) / DONE
        if _done(s3, bucket, f"{prefix}/{DONE}", marker, tag):  # a retry does not transcode again
            return json.loads(marker.read_text())
        src, out = Path(tmp) / "source", Path(tmp) / "out"
        s3.download_file(bucket, source, str(src))
        result = {"sub": sub, "recipeId": recipe_id, "source": tag, "audioKey": f"{prefix}/audio.flac",
                  **prepare(src, out)}
        files = [p for p in out.rglob("*") if p.is_file()]
        with ThreadPoolExecutor(max_workers=16) as pool:
            list(pool.map(lambda p: s3.upload_file(str(p), bucket, f"{prefix}/{p.relative_to(out).as_posix()}"), files))
        marker.write_text(json.dumps(result))
        s3.upload_file(str(marker), bucket, f"{prefix}/{DONE}")  # last, so it only exists when all else does
    return result


def _done(s3, bucket: str, key: str, path: Path, tag: str) -> bool:
    from botocore.exceptions import ClientError

    try:
        s3.download_file(bucket, key, str(path))
    except ClientError as exc:
        if exc.response["ResponseMetadata"]["HTTPStatusCode"] in (403, 404):
            return False
        raise
    return json.loads(path.read_text()).get("source") == tag


def handler(event, context):
    import boto3
    from botocore.config import Config

    return run(boto3.client("s3", config=Config(max_pool_connections=16)), os.environ["MEDIA_BUCKET"], event)
