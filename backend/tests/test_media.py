import shutil
import subprocess

import pytest

from andaaz import media

pytestmark = pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg not installed")


@pytest.fixture
def clip(tmp_path):
    path = tmp_path / "in.mp4"
    subprocess.run(["ffmpeg", "-nostdin", "-f", "lavfi", "-i", "testsrc=d=3:s=320x240", "-f", "lavfi",
                    "-i", "sine=d=3", "-shortest", str(path)], check=True, capture_output=True)
    return path


def test_prepare_writes_proxy_audio_and_half_second_frames(clip, tmp_path):
    out = tmp_path / "work"
    assert media.prepare(clip, out) == pytest.approx(3, abs=0.2)
    assert (out / "proxy.mp4").stat().st_size and (out / "audio.flac").stat().st_size
    names = sorted(p.name for p in (out / "frames").iterdir())
    assert names[:3] == ["000000000.jpg", "000000500.jpg", "000001000.jpg"]
    assert len(names) in (6, 7)


def test_prepare_rejects_long_video(clip, tmp_path, monkeypatch):
    monkeypatch.setattr(media, "MAX_SECONDS", 2)
    with pytest.raises(ValueError):
        media.prepare(clip, tmp_path / "work")
