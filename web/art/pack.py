"""Turn the rendered frames into the small files the website serves.

python art/pack.py RENDERS public      (RENDERS holds pan/, katori/, action/ and film/; parts that are missing are skipped)
"""
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
from PIL import Image

FPS = 12
LENGTH = 120  # seconds, the same as the sample recipe
SIDE = 180  # of one bowl


def save(picture: Image.Image, to: Path, quality: int) -> None:
    to.parent.mkdir(parents=True, exist_ok=True)
    picture.save(to, "WEBP", quality=quality, alpha_quality=40, method=6)


def lifted(path: Path) -> Image.Image:
    """Without its shadow: the page draws that itself, so it is smooth, suits both themes and costs no bytes."""
    pixels = np.asarray(Image.open(path).convert("RGBA")).astype(np.float32)
    light = np.clip((pixels[..., :3].max(axis=2) - 14) / 26, 0, 1)
    pixels[..., 3] *= np.where(pixels[..., 3] < 245, light, 1)
    return Image.fromarray(pixels.round().astype(np.uint8))


def pan(source: Path, out: Path) -> None:
    def one(path: Path) -> None:
        n = int(path.stem)
        picture = lifted(path)
        save(picture.resize((880, 880), Image.LANCZOS), out / f"pan/l/{n:03}.webp", 35)
        if n % 2 == 0:
            save(picture.resize((560, 560), Image.LANCZOS), out / f"pan/s/{n:03}.webp", 45)

    with ThreadPoolExecutor(6) as pool:
        list(pool.map(one, sorted(source.glob("[0-9]*.png"))))


def strips(source: Path, out: Path, side: int = SIDE) -> None:
    def one(folder: Path) -> None:
        frames = sorted(folder.glob("*.png"))
        if len(frames) != 25:
            return
        small = [lifted(f).resize((side, side), Image.LANCZOS) for f in frames]
        strip = Image.new("RGBA", (side * 25, side))
        for n, frame in enumerate(small):
            strip.paste(frame, (side * n, 0))
        save(strip, out / f"{folder.name}-pour.webp", 45)
        save(small[-1], out / f"{folder.name}.webp", 80)

    with ThreadPoolExecutor(6) as pool:
        list(pool.map(one, (f for f in source.iterdir() if f.is_dir())))


def actions(source: Path, out: Path) -> None:
    strips(source, out, 240)
    if (source / "packet.json").exists():  # where the label is in every picture
        shutil.copy(source / "packet.json", out.parents[1] / "src/lib/packet.json")


def film(source: Path, out: Path, ffmpeg: str) -> None:
    """Frames were only rendered where something moves. Each one is held until the next."""
    frames = sorted(source.glob("[0-9]*.png"))
    if not frames:
        return
    starts = [int(f.stem) / FPS for f in frames] + [LENGTH]
    lines = [f"file '{f.resolve().as_posix()}'\nduration {b - a:.5f}" for f, a, b in zip(frames, starts, starts[1:])]
    lines.append(f"file '{frames[-1].resolve().as_posix()}'")
    (out / "sample").mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as folder:
        listing = Path(folder) / "frames.txt"
        listing.write_text("\n".join(lines), encoding="utf-8")
        subprocess.run([ffmpeg, "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(listing), "-t", str(LENGTH),
                        "-vf", f"fps={FPS},format=yuv420p", "-c:v", "libx264", "-preset", "slow", "-crf", "27", "-g", "24",
                        "-movflags", "+faststart", str(out / "sample/halwa.mp4")], check=True)
    counter = min(frames, key=lambda f: abs(int(f.stem) / FPS - 2))
    save(Image.open(counter).convert("RGB"), out / "sample/counter.webp", 78)


if __name__ == "__main__":
    renders, public = Path(sys.argv[1]), Path(sys.argv[2])
    for make, name, *more in ((pan, "pan"), (strips, "katori"), (actions, "action"), (film, "film", sys.argv[3] if len(sys.argv) > 3 else "ffmpeg")):
        if (renders / name).is_dir():
            make(renders / name, public / {"katori": "food", "action": "act"}.get(name, ""), *more)
