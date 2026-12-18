"""Cheap measurements of sound and picture. Runs next to ffmpeg, so no pydantic here."""
from pathlib import Path

import numpy as np
from PIL import Image

RATE = 16000
HOP = RATE // 10  # sound is measured every 0.1 s
FRAME_S = 0.5
DARK = 14  # mean brightness (0-255) below which nothing can be made out


def measure(pcm: bytes, frames: list[Path]) -> dict:
    sound = np.frombuffer(pcm[:len(pcm) // 2 * 2], dtype="<i2").astype(np.float32) / 32768
    n = len(sound) // HOP
    loud, hiss = np.zeros(n), np.zeros(n)
    for a in range(0, n, 3000):  # five minutes at a time keeps memory flat
        block = sound[a * HOP:min(a + 3000, n) * HOP].reshape(-1, HOP)
        power = np.abs(np.fft.rfft(block, axis=1)) ** 2
        loud[a:a + len(block)] = np.sqrt((block ** 2).mean(axis=1))
        # Frying and pouring live above 3 kHz, voices mostly below.
        hiss[a:a + len(block)] = power[:, 300:].sum(axis=1) / (power.sum(axis=1) + 1e-9)
    small = []
    for path in frames:
        with Image.open(path) as im:
            im.draft("L", (96, 96))
            small.append(np.asarray(im.convert("L").resize((32, 32)), dtype=np.float32))
    pics = np.stack(small) if small else np.zeros((0, 32, 32), np.float32)
    motion = np.zeros(len(pics))
    motion[1:] = np.abs(np.diff(pics, axis=0)).mean(axis=(1, 2))
    # Change that stays: a hand passing by cancels out, milk in the pan does not.
    lasting = np.zeros(len(pics))
    for k in range(3, len(pics) - 3):
        lasting[k] = np.abs(np.median(pics[k + 1:k + 4], axis=0) - np.median(pics[k - 3:k], axis=0)).mean()
    return {"loud": _r(loud), "hiss": _r(hiss), "motion": _r(motion), "lasting": _r(lasting),
            "bright": _r(pics.mean(axis=(1, 2)) if len(pics) else np.zeros(0))}


def _r(a) -> list[float]:
    return [round(float(x), 4) for x in a]


def silences(sig: dict, shortest: float = 0.3) -> list[tuple[float, float]]:
    loud = np.asarray(sig["loud"])
    if not len(loud):
        return []
    quiet = loud <= max(np.percentile(loud, 10) * 1.5, 0.003)
    edges = np.flatnonzero(np.diff(np.concatenate([[0], quiet.astype(int), [0]])))
    return [(round(int(a) / 10, 1), round(int(b) / 10, 1)) for a, b in edges.reshape(-1, 2) if (b - a) / 10 >= shortest]


def candidates(sig: dict, limit: int) -> list[float]:
    """Times where something may have gone in. Wrong guesses only cost one look."""
    scored: list[tuple[float, float]] = []
    for name, hop in (("lasting", FRAME_S), ("motion", FRAME_S)):
        scored += _peaks(np.asarray(sig[name]), hop)
    hiss = np.asarray(sig["hiss"]) * (np.asarray(sig["loud"]) > 0.005)
    if len(hiss) > 10:
        rise = np.zeros(len(hiss))
        rise[5:-5] = [hiss[k:k + 5].mean() - hiss[k - 5:k].mean() for k in range(5, len(hiss) - 5)]
        scored += _peaks(np.maximum(rise, 0), 0.1)
    picked: list[float] = []
    for _, t in sorted(scored, key=lambda x: (-x[0], x[1])):
        if len(picked) == limit:
            break
        if all(abs(t - p) >= 3 for p in picked):
            picked.append(t)
    return sorted(picked)


def _peaks(x: np.ndarray, hop: float) -> list[tuple[float, float]]:
    if len(x) < 5:
        return []
    middle = np.median(x)
    spread = np.median(np.abs(x - middle)) * 1.4826 + 1e-3
    z = (x - middle) / spread
    return [(float(min(z[k], 50)), round(k * hop, 1)) for k in range(1, len(x) - 1)
            if z[k] >= 4 and x[k] >= x[k - 1] and x[k] > x[k + 1]]


def dark_spans(sig: dict) -> list[tuple[float, float]]:
    dark = np.asarray(sig["bright"]) < DARK
    edges = np.flatnonzero(np.diff(np.concatenate([[0], dark.astype(int), [0]])))
    return [(int(a) * FRAME_S, int(b) * FRAME_S) for a, b in edges.reshape(-1, 2) if (b - a) * FRAME_S >= 2]
