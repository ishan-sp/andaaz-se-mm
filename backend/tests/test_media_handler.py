import json
from pathlib import Path

import pytest
from botocore.exceptions import ClientError

from andaaz import media_handler

SUB = "11111111-1111-1111-1111-111111111111"
RID = "22222222-2222-2222-2222-222222222222"
BASE = f"work/{SUB}/{RID}"


class FakeS3:
    def __init__(self, etag='"abc"'):
        self.etag, self.files = etag, {f"raw/{SUB}/{RID}/source": b"video"}

    def head_object(self, Bucket, Key):
        return {"ETag": self.etag}

    def download_file(self, bucket, key, path):
        if key not in self.files:
            raise ClientError({"Error": {"Code": "404"}, "ResponseMetadata": {"HTTPStatusCode": 404}}, "HeadObject")
        Path(path).write_bytes(self.files[key])

    def upload_file(self, path, bucket, key):
        self.files[key] = Path(path).read_bytes()


@pytest.fixture
def runs(monkeypatch):
    calls = []

    def fake_prepare(src, out):
        calls.append(src)
        (out / "frames").mkdir(parents=True)
        for name in ("proxy.mp4", "frames/000000000.jpg"):
            (out / name).write_bytes(b"x")
        return {"duration": 12.5, "frames": 1, "hasAudio": False}

    monkeypatch.setattr(media_handler, "prepare", fake_prepare)
    return calls


def test_uploads_results_under_the_work_prefix(runs):
    s3 = FakeS3()
    out = media_handler.run(s3, "b", {"sub": SUB, "recipeId": RID})
    assert {k for k in s3.files if k.startswith("work/")} == {
        f"{BASE}/proxy.mp4", f"{BASE}/frames/000000000.jpg", f"{BASE}/prepared.json"}
    assert out["duration"] == 12.5 and out["source"] == "abc-2" and json.loads(s3.files[f"{BASE}/prepared.json"]) == out


def test_a_retry_skips_the_transcode_but_a_new_upload_does_not(runs):
    s3, event = FakeS3(), {"sub": SUB, "recipeId": RID}
    first = media_handler.run(s3, "b", event)
    assert media_handler.run(s3, "b", event) == first and len(runs) == 1
    s3.etag = '"def"'
    assert media_handler.run(s3, "b", event)["source"] == "def-2" and len(runs) == 2


@pytest.mark.parametrize("bad", ["../other", "a/b", "", "x" * 80])
def test_rejects_ids_that_could_escape_the_prefix(bad):
    with pytest.raises(ValueError):
        media_handler.run(FakeS3(), "b", {"sub": bad, "recipeId": RID})
