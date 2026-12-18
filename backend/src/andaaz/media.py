"""ffmpeg preparation: one proxy video, its audio, a frame every half second, and cheap signals. One clock."""
import json
import subprocess
from pathlib import Path

from .engine.signals import measure

MAX_SECONDS = 1200
# Uploads are untrusted: no shell, no stdin, local files only.
SAFE = ["-nostdin", "-protocol_whitelist", "file"]


class Rejected(Exception):
    """The file cannot be used. The message is written for the user."""


def _run(args: list[str], *, text: bool = True):
    return subprocess.run(args, check=True, capture_output=True, text=text, timeout=780).stdout


def _probe(path: Path) -> dict:
    return json.loads(_run(["ffprobe", "-v", "error", "-protocol_whitelist", "file", "-show_entries",
                            "format=duration:stream=codec_type:stream_disposition=attached_pic", "-of", "json",
                            str(path)]))


def _box(size: int) -> str:
    return (f"scale='min({size},iw)':'min({size},ih)':force_original_aspect_ratio=decrease:force_divisible_by=2")


def prepare(src: Path, out: Path) -> dict:
    try:
        info = _probe(src)
    except subprocess.CalledProcessError as exc:
        raise Rejected("This file can't be read as a video.") from exc
    streams = info.get("streams", [])
    if not any(s["codec_type"] == "video" and not s.get("disposition", {}).get("attached_pic") for s in streams):
        raise Rejected("This file has no video in it.")
    sound = any(s["codec_type"] == "audio" for s in streams)
    # Browser recordings often carry no duration, so this is only an early exit. The proxy decides.
    claimed = info.get("format", {}).get("duration")
    if claimed and float(claimed) > MAX_SECONDS:
        raise Rejected("This video is longer than 20 minutes.")

    proxy, frames = out / "proxy.mp4", out / "frames"
    frames.mkdir(parents=True, exist_ok=True)
    audio = ["-map", "0:a:0", "-c:a", "aac", "-af", "aresample=async=1:first_pts=0"] if sound else ["-an"]
    try:
        _run(["ffmpeg", *SAFE, "-i", str(src), "-t", str(MAX_SECONDS + 2), "-map", "0:V:0",
              "-vf", f"{_box(1280)},fps=30:start_time=0,format=yuv420p", "-c:v", "libx264", "-preset", "veryfast",
              "-force_key_frames", "expr:gte(t,n_forced)", *audio, "-movflags", "+faststart", str(proxy)])
        duration = float(_probe(proxy)["format"]["duration"])
        if duration > MAX_SECONDS + 1:
            raise Rejected("This video is longer than 20 minutes.")
        pcm = b""
        if sound:
            _run(["ffmpeg", *SAFE, "-i", str(proxy), "-vn", "-ac", "1", "-ar", "16000", str(out / "audio.flac")])
            pcm = _run(["ffmpeg", *SAFE, "-i", str(out / "audio.flac"), "-f", "s16le", "-"], text=False)
        _run(["ffmpeg", *SAFE, "-i", str(proxy), "-vf", f"fps=2:start_time=0,{_box(768)}",
              str(frames / "n%08d.jpg")])
    except (subprocess.CalledProcessError, KeyError, ValueError) as exc:
        raise Rejected("This video is damaged or uses a format we can't read.") from exc
    names = []
    for n, f in enumerate(sorted(frames.glob("n*.jpg"))):
        names.append(f.rename(frames / f"{n * 500:09d}.jpg"))
    if not names:
        raise Rejected("This file has no video in it.")
    (out / "signals.json").write_text(json.dumps(measure(pcm, names)))
    return {"duration": duration, "frames": len(names), "hasAudio": sound}
