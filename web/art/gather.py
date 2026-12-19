"""Turns finished renders into what the page loads: one sheet and one still per picture, and the words that find it.

python art/gather.py RENDERS        (RENDERS holds produce/, larder/, kitchen/ and katori/; unfinished ones are skipped)
"""
import json
import shutil
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
from PIL import Image

WEB = Path(__file__).parents[1]
FRAMES, ACROSS, SIDE, STILL = 36, 6, 480, 360


def picture(path: Path) -> Image.Image:
    """Without the shadow under it: the page draws that, so it suits any background."""
    pixels = np.asarray(Image.open(path).convert("RGBA")).astype(np.float32)
    light = np.clip((pixels[..., :3].max(axis=2) - 14) / 26, 0, 1)
    pixels[..., 3] *= np.where(pixels[..., 3] < 245, light, 1)
    return Image.fromarray(pixels.round().astype(np.uint8))


LIFT = [round(255 * (1 - (1 - v / 255) ** 1.28)) for v in range(256)]


def brighter(image: Image.Image) -> Image.Image:
    """The page is white, so whites in the pictures have to come closer to it."""
    red, green, blue, alpha = image.split()
    return Image.merge("RGBA", (red.point(LIFT), green.point(LIFT), blue.point(LIFT), alpha))


def one(job: tuple[str, str, str]) -> str:
    folder, name, group = Path(job[0]), job[1], job[2]
    frames = sorted(folder.glob("*.png"))
    out = WEB / "public/pics"
    sheet_path = out / f"{name}-sheet.webp"
    if sheet_path.exists() and sheet_path.stat().st_mtime > max(f.stat().st_mtime for f in [*frames, Path(__file__)]):
        return name
    load = picture if group == "katori" else lambda p: Image.open(p).convert("RGBA")  # only katori has a floor
    small = [load(f).resize((SIDE, SIDE), Image.LANCZOS) for f in frames]
    if not name.startswith("flame"):
        small = [brighter(f) for f in small]
    sheet = Image.new("RGBA", (SIDE * ACROSS, SIDE * (FRAMES // ACROSS)))
    for n, frame in enumerate(small):
        sheet.paste(frame, (n % ACROSS * SIDE, n // ACROSS * SIDE))
    sheet.save(sheet_path, "WEBP", quality=62, alpha_quality=60, method=5)
    small[-1].resize((STILL, STILL), Image.LANCZOS).save(out / f"{name}.webp", "WEBP", quality=84, method=6)
    return name


if __name__ == "__main__":
    renders = Path(sys.argv[1])
    (WEB / "public/pics").mkdir(parents=True, exist_ok=True)
    found, jobs = {}, []
    for group in ("produce", "katori", "larder", "kitchen"):  # the first to claim a word keeps it
        found[group] = {}
        listed = Path(__file__).parent / f"names-{group}.json"
        words = json.loads(listed.read_text(encoding="utf-8")) if listed.exists() else {}
        for name, about in sorted(words.items()):
            folder = renders / group / name
            if len(list(folder.glob("*.png"))) == FRAMES:
                file = f"cut-{name}" if group == "katori" else name
                jobs.append((str(folder), file, group))
                found[group][file] = about
    with ProcessPoolExecutor(6) as pool:
        list(pool.map(one, jobs))
    (WEB / "src/lib/pictures.json").write_text(json.dumps(found, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    if (renders / "larder/packet.json").exists():  # where the blank label is in every frame
        shutil.copy(renders / "larder/packet.json", WEB / "src/lib/packet.json")
    print({k: len(v) for k, v in found.items()})
