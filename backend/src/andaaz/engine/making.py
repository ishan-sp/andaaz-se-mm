"""How one recipe was made, as data for the screen that shows it. Read from the run; nothing here calls a model.

The web app mirrors this in web/src/lib/making.ts: change both together.
"""
import json
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO

import numpy as np
from PIL import Image

from ..contracts import Quantity
from . import signals
from .audit import SLOT
from .contracts import Event, Mention, RawAmount, Timeline
from .index import FrameIndex
from .measure import refusal
from .numbers import show
from .reconcile import ACCEPT, canonical, corrected, gap, identity, score, time_prior
from .view import TimelineView

VERSION = 1
MAX_FRAMES, TILE, ACROSS = 240, 240, 16
POINTS = 360  # of each signal: a screen has no room for more
ANSWER = 6000  # characters of one raw answer


def _curve(values: list[float]) -> list[float]:
    """The peak of each stretch, from 0 to 1."""
    v = np.asarray(values, dtype=np.float32)
    if not len(v):
        return []
    top = float(np.percentile(v, 99.5)) or 1.0
    return [round(float(min(part.max() / top, 1)), 3) for part in np.array_split(v, min(POINTS, len(v)))]


def _answer(answer) -> str | None:
    if answer is None:
        return None
    text = json.dumps(answer, ensure_ascii=False, indent=1)
    return text if len(text) <= ANSWER else text[:ANSWER] + "\n... shortened here"


def _near(index: FrameIndex) -> list[dict]:
    """Every indexed frame placed in a small room, with the four frames most like it. The room keeps the three directions in which
    the pictures differ most; likeness itself is measured on the full vectors."""
    v = index.vectors.astype(np.float32)
    if len(v) < 4:
        return []
    flat = v - v.mean(axis=0)
    _, _, axes = np.linalg.svd(flat, full_matrices=False)
    at = flat @ axes[:3].T
    at = at / (np.abs(at).max(axis=0) + 1e-9)
    alike = v @ v.T
    np.fill_diagonal(alike, -1)
    return [{"t": t, "at": [round(float(x), 3) for x in at[n]], "near": [[index.times[k], round(float(alike[n, k]), 3)] for k in np.argsort(-alike[n])[:4]]}
            for n, t in enumerate(index.times)]


def _pairs(mentions: list[Mention], events: list[Event], tl: Timeline) -> list[dict]:
    """Each food she named against each moment something went in: the score, and the three numbers it is made of."""
    meant, _ = corrected(mentions)
    home = {m: set(i.event_ids) for i in tl.items for m in i.mention_ids}
    out = []
    for m in meant:
        if m.kind != "ingredient" or m.polarity == "not_added":
            continue
        rows = [{"mention": m.id, "event": e.id, "name": identity(m, e), "time": round(max(
                    time_prior(m.tense, gap(m, e)), 0.3 if identity(m, e) >= 0.8 else 0), 3),
                 "sure": round(0.5 + 0.5 * e.confidence, 3), "score": round(score(m, e), 3),
                 "won": e.id in home.get(m.id, ())} for e in events if e.kind == "add"]
        rows.sort(key=lambda r: (not r["won"], -r["score"], r["event"]))
        out += [r for r in rows if r["won"] or r["score"] > 0][:5]
    return out


def build(tl: Timeline, sig: dict, parts: dict[str, dict] | None = None, index: FrameIndex | None = None,
          measures: dict[str, float] | None = None) -> dict:
    """`parts` holds each stage's saved result. Without it, only what can be worked out again is returned."""
    parts, view = parts or {}, TimelineView(tl)
    seen = [Event.model_validate(e) for e in parts.get("vision", {}).get("events", [])] or tl.events
    mentions = [Mention.model_validate(m) for m in parts.get("speech", {}).get("mentions", [])] or tl.mentions
    calls, amounts, cases = [], [], []
    for stage, part in parts.items():
        for c in sorted(part.get("calls") or [], key=lambda c: c["at"]):
            calls.append({"id": f"c{len(calls) + 1}", "stage": stage, **c, "answer": _answer(c["answer"])})
            mine = {"call": calls[-1]["id"], "tools": c.get("tools", [])}
            if c["for"] == "amount":
                raw = RawAmount.model_validate(c["answer"]) if c["answer"] else None
                now = view.items.get(c["item"])
                amounts.append(mine | {
                    "item": c["item"], "name": c["name"], "times": c["times"], "said": raw and _range(raw),
                    "against": raw and raw.scale_reference, "confidence": raw and raw.confidence,
                    "refused": refusal(raw, measures or {}) if raw else "The model did not answer.",
                    "kept": show(now.quantity) if raw and now and now.quantity.source == "seen" else None})
            elif c["for"] == "case":
                cases.append(mine | {"question": c["question"], "name": c["item"], "group": c["group"],
                                     "start": c["start"], "finding": c["answer"]})
    live = {i.id: i for i in tl.items}
    peaks = signals.candidates(sig, max(4, int(tl.duration / 30))) if sig.get("motion") else []
    return {
        "version": VERSION, "duration": tl.duration, "recorded": bool(calls),
        "sound": _curve(sig.get("loud", [])), "hiss": _curve(sig.get("hiss", [])),
        "motion": _curve(sig.get("motion", [])), "lasting": _curve(sig.get("lasting", [])), "peaks": peaks,
        "words": [[w.start, w.end, w.text] for w in tl.words[:1500]], "word_count": len(tl.words),
        "mentions": [{"id": m.id, "kind": m.kind, "first": m.first_word, "last": m.last_word, "start": m.start,
                      "end": m.end, "quote": m.quote, "means": m.ingredient if m.kind == "ingredient" else m.gloss,
                      "tense": m.tense, "polarity": m.polarity, "takes_back": m.takes_back,
                      "amount": show(m.heard) if m.heard else None} for m in mentions],
        "events": [{"id": e.id, "kind": e.kind, "start": e.start, "end": e.end, "name": canonical(e.ingredient),
                    "look": e.look, "confidence": e.confidence, "looks": e.detectors} for e in seen],
        "map": _near(index) if index else [],
        "pairs": _pairs(mentions, seen, tl), "accept": ACCEPT,
        "items": [{"id": i.id, "name": i.name, "group": i.group, "mentions": i.mention_ids, "events": i.event_ids,
                   "start": i.start, "note": i.conflict, "used": i.included,
                   "amount": show(i.quantity) if i.quantity.source != "unknown" else None,
                   "source": i.quantity.source} for i in tl.items],
        "cases": cases, "amounts": amounts,
        "steps": [{"id": s.id, "template": s.text, "start": s.start, "end": s.end,
                   "slots": {f"{kind}:{ref}": view.text(f"{{{kind}:{ref}}}") for kind, ref in SLOT.findall(s.text)
                             if kind == "time" or ref in live}} for s in tl.steps],
        "calls": calls,
        "stages": {k: {"seconds": s, "cost": tl.coverage.cost_usd.get(k, 0)} for k, s in tl.coverage.seconds.items()},
        "notes": tl.coverage.notes,
    }


def _range(raw: RawAmount) -> str | None:
    if raw.low is None or raw.high is None or not raw.unit or raw.low > raw.high or raw.low <= 0:
        return None
    return show(Quantity(source="seen", low=raw.low, high=raw.high, unit=raw.unit))


def frame_times(made: dict, last_frame: float, most: int = MAX_FRAMES) -> list[float]:
    """The frames worth showing: those the engine used, then the rest spread evenly."""
    def snap(t: float) -> float:
        return min(max(round(t * 2) / 2, 0.0), last_frame)

    wanted = [t for c in made["calls"] for t in c.get("times", [])] + [m["t"] for m in made["map"]]
    wanted += [x for e in made["events"] for x in (e["start"], e["end"])]
    count = int(last_frame * 2) + 1
    if count <= most:
        return [n / 2 for n in range(count)]
    used = sorted({snap(t) for t in wanted})
    if len(used) > most * 0.7:
        used = [used[int(k)] for k in np.linspace(0, len(used) - 1, int(most * 0.7))]
    spread = [snap(float(t)) for t in np.linspace(0, last_frame, most - len(used))]
    return sorted({*used, *spread})


def storyboard(frame: Callable[[float], bytes], times: list[float]) -> tuple[bytes, dict]:
    """All of them on one picture, so the screen needs a single request."""
    def small(t: float):
        try:
            with Image.open(BytesIO(frame(t))) as im:
                im.draft("RGB", (TILE * 2, TILE * 2))
                im = im.convert("RGB")
                im.thumbnail((TILE, TILE))
                return t, im
        except FileNotFoundError:
            return t, None

    with ThreadPoolExecutor(max_workers=12) as pool:
        tiles = [(t, im) for t, im in pool.map(small, times) if im]
    if not tiles:
        raise FileNotFoundError("no frames are kept")
    w, h = tiles[0][1].size
    sheet = Image.new("RGB", (w * min(ACROSS, len(tiles)), h * -(-len(tiles) // ACROSS)))
    for n, (_, im) in enumerate(tiles):
        sheet.paste(im, (n % ACROSS * w, n // ACROSS * h))
    out = BytesIO()
    sheet.save(out, "JPEG", quality=72, optimize=True)
    return out.getvalue(), {"times": [t for t, _ in tiles], "across": ACROSS, "width": w, "height": h}
