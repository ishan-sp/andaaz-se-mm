"""ffmpeg preparation: one proxy video, its audio, and a frame every half second."""
import subprocess
from pathlib import Path

MAX_SECONDS = 1200
# Uploads are untrusted: no shell, no stdin, local files only.
SAFE = ["-nostdin", "-protocol_whitelist", "file"]


def _run(args: list[str]) -> str:
    return subprocess.run(args, check=True, capture_output=True, text=True, timeout=780).stdout


def prepare(src: Path, out: Path) -> float:
    duration = float(_run(["ffprobe", "-v", "error", "-protocol_whitelist", "file", "-show_entries",
                           "format=duration", "-of", "csv=p=0", str(src)]))
    if duration > MAX_SECONDS:
        raise ValueError("video longer than 20 minutes")
    proxy, frames = out / "proxy.mp4", out / "frames"
    frames.mkdir(parents=True, exist_ok=True)
    _run(["ffmpeg", *SAFE, "-i", str(src), "-vf", "scale=-2:720,fps=30", "-c:v", "libx264",
          "-preset", "veryfast", "-c:a", "aac", "-movflags", "+faststart", str(proxy)])
    _run(["ffmpeg", *SAFE, "-i", str(proxy), "-vn", "-ac", "1", "-ar", "16000", str(out / "audio.flac")])
    _run(["ffmpeg", *SAFE, "-i", str(proxy), "-vf", "fps=2,scale=768:-2", str(frames / "n%08d.jpg")])
    for n, f in enumerate(sorted(frames.glob("n*.jpg"))):
        f.rename(frames / f"{n * 500:09d}.jpg")
    return duration
