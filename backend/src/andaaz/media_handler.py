"""Lambda entry point for the Prepare step: raw upload in, work/ files out."""
import os
import re
import tempfile
from pathlib import Path

from .media import prepare

ID = re.compile(r"[A-Za-z0-9-]{1,64}")


def run(s3, bucket: str, event: dict) -> dict:
    sub, recipe_id = event["sub"], event["recipeId"]
    if not (ID.fullmatch(sub) and ID.fullmatch(recipe_id)):
        raise ValueError("bad id")
    prefix = f"work/{sub}/{recipe_id}"
    # Warm Lambdas keep /tmp, so clean up after every run.
    with tempfile.TemporaryDirectory() as tmp:
        src, out = Path(tmp) / "source", Path(tmp) / "out"
        s3.download_file(bucket, f"raw/{sub}/{recipe_id}/source", str(src))
        duration = prepare(src, out)
        for path in out.rglob("*"):
            if path.is_file():
                s3.upload_file(str(path), bucket, f"{prefix}/{path.relative_to(out).as_posix()}")
    return {"sub": sub, "recipeId": recipe_id, "duration": duration, "audioKey": f"{prefix}/audio.flac"}


def handler(event, context):
    import boto3

    return run(boto3.client("s3"), os.environ["MEDIA_BUCKET"], event)
