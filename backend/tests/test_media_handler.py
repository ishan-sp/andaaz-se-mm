from pathlib import Path

import pytest

from andaaz import media_handler

SUB = "11111111-1111-1111-1111-111111111111"
RID = "22222222-2222-2222-2222-222222222222"


class FakeS3:
    def __init__(self):
        self.uploaded = []

    def download_file(self, bucket, key, path):
        assert key == f"raw/{SUB}/{RID}/source"
        Path(path).write_bytes(b"video")

    def upload_file(self, path, bucket, key):
        assert Path(path).exists()
        self.uploaded.append(key)


def fake_prepare(src, out):
    (out / "frames").mkdir(parents=True)
    for name in ("proxy.mp4", "audio.flac", "frames/000000000.jpg"):
        (out / name).write_bytes(b"x")
    return 12.5


def test_uploads_results_under_the_work_prefix(monkeypatch):
    s3 = FakeS3()
    monkeypatch.setattr(media_handler, "prepare", fake_prepare)
    out = media_handler.run(s3, "b", {"sub": SUB, "recipeId": RID})
    base = f"work/{SUB}/{RID}"
    assert sorted(s3.uploaded) == [f"{base}/audio.flac", f"{base}/frames/000000000.jpg", f"{base}/proxy.mp4"]
    assert out == {"sub": SUB, "recipeId": RID, "duration": 12.5, "audioKey": f"{base}/audio.flac"}


@pytest.mark.parametrize("bad", ["../other", "a/b", "", "x" * 80])
def test_rejects_ids_that_could_escape_the_prefix(bad):
    with pytest.raises(ValueError):
        media_handler.run(FakeS3(), "b", {"sub": bad, "recipeId": RID})
