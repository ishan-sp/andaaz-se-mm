"""How the sample was made, for the same screen real recipes use: python -m andaaz.sample_making ../web/public/sample

The sample's video is an illustration, so no model ever watched it. The frames, the signals, the scores, the rules and
the cuts are worked out from it by the real code. The model answers are written here by hand, and the screen says so.
"""
import json
import sys
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image

from . import sample
from .engine import making
from .engine.contracts import Item, RawAmount
from .engine.index import FrameIndex
from .engine.investigate import question
from .engine.reconcile import reconcile
from .media import prepare
from .transcript import frame_name

LAST = sample.SECONDS - 0.5


def look(a: float, b: float, result: str = "") -> dict:
    times = sorted({round((a + (b - a) * k / 8) * 2) / 2 for k in range(9)})
    return {"name": "look_at_frames", "input": {"from_s": a, "to_s": b},
            "result": result or ", ".join(f"{n}={t}s" for n, t in enumerate(times, 1))}


def cases(items: list[Item]) -> list[dict]:
    """What the agent asked for and answered, for each case the rules could not settle."""
    script = {
        "saffron": ([{"name": "search_frames", "input": {"query": "orange strands dropped into a pan"},
                      "result": "112.0s, 97.0s, 68.0s"}, look(106, 119),
                     {"name": "read_transcript", "input": {"from_s": 104, "to_s": 119},
                      "result": "namak mat daalna thoda kesar bhi daal do"}], {"verdict": "cannot_tell", "confidence": 0.3}),
        None: ([look(72, 77), look(73.5, 75.5)], {"verdict": "cannot_tell", "confidence": 0.4}),
        "milk": ([look(58, 64)], {"verdict": "found", "start": 60, "end": 62, "ingredient": "milk", "confidence": 0.95}),
        "raisin": ([look(98, 103), {"name": "list_events", "input": {"from_s": 95, "to_s": 105},
                                    "result": "e11 add cashew 97.0-98.0s"}, look(99.5, 101.5)],
                   {"verdict": "cannot_tell", "confidence": 0.5}),
    }
    out = []
    for i in items:
        if question(i) and i.name in script:
            tools, answer = script[i.name]
            out.append({"for": "case", "item": i.name, "group": i.group, "start": i.start, "question": question(i),
                        "tools": tools, "answer": answer})
    return out


def parts(tl) -> dict[str, dict]:
    events = [e.model_dump(mode="json") for e in tl.events]
    grid = [float(t) for t in range(sample.SECONDS)]
    sheets = [grid[k:k + 9] for k in range(0, len(grid) - 1, 8)]
    sheets = [s for s in sheets if not 51 <= s[0] <= s[-1] <= 58]

    def hits(times: list[float], kinds: tuple[str, ...]) -> dict:
        found = []
        for e in tl.events:
            inside = [n for n, t in enumerate(times, 1) if e.start <= t <= e.end]
            if inside and e.kind in kinds:
                found.append({"first_tile": inside[0], "last_tile": inside[-1], "kind": e.kind, "look": e.look,
                              "confidence": e.confidence} | ({"ingredient": e.ingredient} if e.ingredient else {}))
        return {"hits": found}

    def near(t: float) -> list[float]:
        return [min(max(round(t * 2) / 2 + k / 2, 0), LAST) for k in range(-4, 5)]

    every = ("add", "stir", "heat", "state_change", "transfer")
    watch = [{"for": "sweep", "times": s, "answer": hits(s, every)} for s in sheets]
    watch += [{"for": "closeup", "times": t, "answer": hits(t, ("add", "state_change"))}
              for t in (near((e.start + e.end) / 2) for e in tl.events if e.kind == "add")]
    spoken = {"steps": [{"id": f"s{n}", "first_word": a, "last_word": b} for n, (a, b) in enumerate(
        [(0, 12), (13, 29), (30, 38), (39, 53), (54, len(tl.words) - 1)], 1)],
        "mentions": [{"kind": m.kind, "first_word": m.first_word, "last_word": m.last_word, "tense": m.tense,
                      "polarity": m.polarity} | ({"ingredient": m.ingredient} if m.ingredient else {})
                     | ({"takes_back": m.takes_back} if m.takes_back else {}) for m in tl.mentions]}
    first = reconcile(tl.mentions, tl.events)
    judged = {
        "carrot": ([21.0, 25.0, 29.0], RawAmount(visible=True, low=3, high=4, unit="cup", scale_reference="brass bowl",
                                                 confidence=0.8)),
        "cardamom": ([81.0, 81.5, 82.0], RawAmount(visible=True, low=0.25, high=2, unit="tsp",
                                                   scale_reference="her fingers", confidence=0.7)),
        "cashew": ([97.0, 97.5, 98.0], RawAmount(visible=False, confidence=0.3))}
    amounts = [{"for": "amount", "item": i.id, "name": i.name, "times": judged[i.name][0],
                "answer": judged[i.name][1].model_dump(mode="json", exclude_none=True)}
               for i in tl.items if i.name in judged]
    amounts[0]["tools"] = [look(20, 30)]
    good = {"steps": [{"id": s.id, "text": s.text} | ({"look_for": s.look_for} if s.look_for else {}) for s in tl.steps]}
    bad = json.loads(json.dumps(good))
    sugar, cardamom = (next(i.id for i in tl.items if i.name == n) for n in ("sugar", "cardamom"))
    bad["steps"][3]["text"] = bad["steps"][3]["text"].replace(f"{{item:{sugar}}}", "half a cup of sugar")
    write = [{"for": "steps", "fix": [], "answer": bad},
             {"for": "steps", "fix": [
                 "step s4: write amounts and times only as {item:..} or {time:..}",
                 f"step s4: use each of these once and no other item: {[sugar, cardamom]}"], "answer": good},
             {"for": "help", "answer": sample.HELP.model_dump(mode="json", exclude_none=True)},
             {"for": "hers", "language": "Hindi", "answer": {"lines": [{"id": k, "text": a.hers} for k, a in tl.asked.items()]}}]
    sizes = {"speech": [(5200, 1900, 9.8)], "sweep": (1900, 210, 2.4), "closeup": (1900, 150, 2.1), "case": (6400, 420, 8.6),
             "counter": (4100, 260, 4.9), "amount": (3900, 190, 5.2), "steps": (2100, 520, 6.1), "help": (1300, 480, 5.6),
             "hers": (700, 380, 3.9)}
    lanes = {"vision": 8, "resolve": 4, "measure": 4}

    def clocked(stage: str, role: str, calls: list[dict]) -> dict:
        free = [0.0] * lanes.get(stage, 1)
        for c in calls:
            size = sizes[c["for"]]
            tokens_in, tokens_out, seconds = size[0] if isinstance(size, list) else size
            lane = free.index(min(free))
            dear = role == "vision"
            c |= {"role": role, "at": round(free[lane], 2), "seconds": seconds, "tokens": [tokens_in, tokens_out],
                  "cost": round((tokens_in * (3 if dear else 1) + tokens_out * (15 if dear else 5)) / 1e6, 5)}
            c.setdefault("tools", [])
            free[lane] += seconds
        tl.coverage.seconds[stage] = round(max(free), 2)
        tl.coverage.cost_usd[stage] = round(sum(c["cost"] for c in calls), 5)
        return {"calls": calls}

    counter = {"for": "counter", "times": [0.0, 2.0, 4.0, 6.0, 8.0, 46.0, 82.0], "answer": {
        "laid_out": [{"ingredient": x.name, "picture": 2, "confidence": 0.9} | (
            {"preparation": x.preparation} if x.preparation else {}) for x in tl.laid], "tools": tl.tools}}
    return {
        "speech": clocked("speech", "fast", [{"for": "speech", "words": [0, len(tl.words) - 1], "answer": spoken}])
        | {"mentions": [m.model_dump(mode="json") for m in tl.mentions]},
        "vision": clocked("vision", "fast", watch) | {"events": events},
        "resolve": clocked("resolve", "vision", [*cases(first), counter]),
        "measure": clocked("measure", "vision", amounts),
        "compose": clocked("compose", "vision", write)}


def thumbnails(folder: Path) -> FrameIndex:
    """Small colour pictures stand in for Titan's vectors: near enough for an illustration, and free."""
    rows, times = [], [float(t) for t in range(sample.SECONDS)]
    for t in times:
        with Image.open(folder / "frames" / frame_name(t)) as im:
            rows.append(np.asarray(im.convert("RGB").resize((16, 9)), dtype=np.float32).ravel() / 255 - 0.5)
    return FrameIndex(times, rows)


def build(folder: Path) -> tuple[dict, bytes]:
    tl = sample.timeline()
    sig = json.loads((folder / "signals.json").read_text())
    # The illustration is silent. Her lines give its sound.
    loud = [0.04] * (sample.SECONDS * 10)
    for w in tl.words:
        for k in range(int(w.start * 10), min(int(w.end * 10) + 1, len(loud))):
            loud[k] = 0.55 + 0.4 * abs(np.sin(k * 1.7 + w.i))
    made = making.build(tl, sig | {"loud": loud, "hiss": [0.0] * len(loud)}, parts(tl), thumbnails(folder))
    made["example"] = True
    picture, made["frames"] = making.storyboard(
        lambda t: (folder / "frames" / frame_name(t)).read_bytes(), making.frame_times(made, LAST))
    return made, picture


if __name__ == "__main__":
    out = Path(sys.argv[1])
    with tempfile.TemporaryDirectory() as temp:
        prepare(out / "halwa.mp4", Path(temp))
        made, picture = build(Path(temp))
    (out / "making.jpg").write_bytes(picture)
    (out / "making.json").write_text(json.dumps(made, ensure_ascii=False, separators=(",", ":")) + "\n",
                                     encoding="utf-8", newline="\n")
