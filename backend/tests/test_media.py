import json
import shutil
import subprocess

import pytest

from andaaz import media

pytestmark = pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg not installed")
PICTURE, SOUND = ["-f", "lavfi", "-i", "testsrc=d=3:s=320x240"], ["-f", "lavfi", "-i", "sine=d=3"]


def make(path, *args):
    subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", *args, str(path)], check=True, capture_output=True)
    return path


def probe(path, *what):
    return subprocess.run(["ffprobe", "-v", "error", *what, "-of", "csv=p=0", str(path)], check=True,
                          capture_output=True, text=True).stdout.split()


@pytest.fixture
def clip(tmp_path):
    return make(tmp_path / "in.mp4", *PICTURE, *SOUND, "-shortest")


def test_writes_proxy_audio_frames_and_signals_on_one_clock(clip, tmp_path):
    out = tmp_path / "work"
    info = media.prepare(clip, out)
    assert info["duration"] == pytest.approx(3, abs=0.2) and info["hasAudio"]
    names = sorted(p.name for p in (out / "frames").iterdir())
    assert names[:3] == ["000000000.jpg", "000000500.jpg", "000001000.jpg"] and len(names) == info["frames"]
    sig = json.loads((out / "signals.json").read_text())
    assert len(sig["motion"]) == len(sig["bright"]) == info["frames"] and len(sig["loud"]) in (29, 30, 31)
    keys = probe(out / "proxy.mp4", "-select_streams", "v", "-skip_frame", "nokey", "-show_entries", "frame=pts_time")
    assert [round(float(k.strip(","))) for k in keys] == [0, 1, 2]  # a clean cut is possible every second


def test_a_video_without_sound(tmp_path):
    info = media.prepare(make(tmp_path / "in.mp4", *PICTURE), tmp_path / "work")
    assert info["hasAudio"] is False and not (tmp_path / "work" / "audio.flac").exists()


def test_a_browser_recording_without_a_duration(tmp_path):
    src = make(tmp_path / "in.webm", *PICTURE, *SOUND, "-shortest", "-c:v", "libvpx", "-c:a", "libopus", "-f", "webm",
               "-live", "1")
    assert probe(src, "-show_entries", "format=duration") in (["N/A"], [])
    assert media.prepare(src, tmp_path / "work")["duration"] == pytest.approx(3, abs=0.3)


def test_ten_bit_phone_video_becomes_playable_everywhere(tmp_path):
    src = make(tmp_path / "in.mp4", *PICTURE, "-pix_fmt", "yuv420p10le", "-c:v", "libx264")
    media.prepare(src, tmp_path / "work")
    assert probe(tmp_path / "work" / "proxy.mp4", "-show_entries", "stream=pix_fmt") == ["yuv420p"]


def test_portrait_video_keeps_its_shape(tmp_path):
    src = make(tmp_path / "in.mp4", "-f", "lavfi", "-i", "testsrc=d=1:s=1080x1920")
    media.prepare(src, tmp_path / "work")
    assert probe(tmp_path / "work" / "proxy.mp4", "-show_entries", "stream=width,height") == ["720,1280"]
    assert probe(tmp_path / "work" / "frames" / "000000000.jpg", "-show_entries", "stream=width,height") == ["432,768"]


def test_sound_that_starts_late_stays_in_time(tmp_path):
    src = make(tmp_path / "in.mp4", *PICTURE, "-itsoffset", "1.5", "-f", "lavfi", "-i", "sine=d=1.5",
               "-map", "0:v", "-map", "1:a")
    media.prepare(src, tmp_path / "work")
    loud = json.loads((tmp_path / "work" / "signals.json").read_text())["loud"]
    first = next(n for n, x in enumerate(loud) if x > 0.01) / 10
    assert first == pytest.approx(1.5, abs=0.2)


def test_long_video_is_turned_down(clip, tmp_path, monkeypatch):
    monkeypatch.setattr(media, "MAX_SECONDS", 1)
    with pytest.raises(media.Rejected, match="longer than 20 minutes"):
        media.prepare(clip, tmp_path / "work")


def test_files_that_are_not_videos_are_turned_down_in_plain_words(tmp_path):
    (tmp_path / "in").write_bytes(b"not a video")
    with pytest.raises(media.Rejected, match="can't be read"):
        media.prepare(tmp_path / "in", tmp_path / "a")
    with pytest.raises(media.Rejected, match="no video"):
        media.prepare(make(tmp_path / "in.mp3", *SOUND), tmp_path / "b")
