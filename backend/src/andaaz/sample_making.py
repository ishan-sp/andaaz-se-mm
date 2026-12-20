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
from .engine.audit import SLOT
from .engine.contracts import RawAmount
from .engine.index import FrameIndex
from .engine.scan import ACROSS, PER_CALL
from .media import prepare
from .transcript import frame_name

LAST = sample.SECONDS - 0.5


def seconds(a: float, b: float) -> list[float]:
    return [k / 2 for k in range(int(a * 2), int(b * 2) + 1)]


def scans(tl) -> list[dict]:
    """The watcher's calls: it saw the plain pours and missed two, as happens in real kitchens."""
    grid, step = seconds(0, LAST), PER_CALL * (ACROSS * ACROSS - 1)
    looks = {"ghee": ("golden liquid", "spoon"), "carrot": ("orange shreds", "bowl"), "milk": ("white liquid", "jug"),
             "sugar": ("white grains", "cup"), "cashew": ("pale nuts", "hand"), None: ("pale powder", "hand")}
    out = []
    for k in range(0, len(grid) - 1, step):
        times = grid[k:k + step + 1]
        out.append({"for": "scan", "times": times, "answer": {"landed": [
            {"first": e.start, "last": e.end, "what": looks[e.ingredient][0], "source": looks[e.ingredient][1], "into": "steel pan",
             "sure": e.confidence} for e in tl.events if "scan" in e.detectors and times[0] <= e.start < times[-1]]}})
    return out


def closer(a: float, b: float, waiting: str, held: dict[float, tuple[str, str]]) -> dict:
    tiles = [{"t": t, "held": held.get(t, ("nothing", "none"))[0], "action": held.get(t, ("nothing", "none"))[1]} for t in seconds(a, b)]
    return {"for": "close", "times": seconds(a, b), "waiting": [waiting], "answer": {"tiles": tiles}}


def parts(tl) -> dict[str, dict]:
    reading = {"steps": [{"title": s.title, "start": s.start, "end": s.end, "text": SLOT.sub("…", s.text)} for s in tl.steps]}
    looks = [closer(75.5, 88.5, "cardamom", {80.5: ("pinched fingers", "held_over"), 81.0: ("pinched fingers", "tips_in"),
                                              81.5: ("pinched fingers", "tips_in"), 82.0: ("pinched fingers", "tips_in")}),
             closer(98.5, 119.5, "saffron", {108.0: ("empty hand", "held_over")})]
    judged = {
        "carrot": ([21.0, 25.0, 29.0], RawAmount(visible=True, low=3, high=4, unit="cup", scale_reference="brass bowl",
                                                 confidence=0.8)),
        "cardamom": ([81.0, 81.5, 82.0], RawAmount(visible=True, low=0.25, high=2, unit="tsp",
                                                   scale_reference="her fingers", confidence=0.7)),
        "cashew": ([97.0, 97.5, 98.0], RawAmount(visible=False, confidence=0.3))}
    amounts = [{"for": "amount", "item": i.id, "name": i.name, "times": judged[i.name][0],
                "answer": judged[i.name][1].model_dump(mode="json", exclude_none=True)}
               for i in tl.items if i.name in judged]
    good = {"steps": [{"id": s.id, "text": s.text} | ({"look_for": s.look_for} if s.look_for else {}) for s in tl.steps]}
    bad = json.loads(json.dumps(good))
    sugar, cardamom = (next(i.id for i in tl.items if i.name == n) for n in ("sugar", "cardamom"))
    bad["steps"][3]["text"] = bad["steps"][3]["text"].replace(f"{{item:{sugar}}}", "half a cup of sugar")
    write = [{"for": "steps", "fix": [], "answer": bad},
             {"for": "steps", "fix": [
                 "step s4: write amounts and times only as {item:..} or {time:..}, and no number she did not say",
                 f"step s4: use each of these once and no other item: {[sugar, cardamom]}"], "answer": good},
             {"for": "help", "answer": sample.HELP.model_dump(mode="json", exclude_none=True)},
             {"for": "hers", "language": "Hindi", "answer": {"lines": [{"id": k, "text": a.hers} for k, a in tl.asked.items()]}}]
    sizes = {"scan": (16200, 420, 7.5), "reading": (14800, 2600, 41.0), "close": (9800, 700, 11.0), "amount": (3900, 190, 5.2),
             "steps": (2100, 520, 6.1), "help": (1300, 480, 5.6), "hers": (700, 380, 3.9)}

    def clocked(stage: str, role: str, calls: list[dict], together: int = 1, after: float = 0.0) -> dict:
        free = [after] * together
        for c in calls:
            tokens_in, tokens_out, took = sizes[c["for"]]
            lane = free.index(min(free))
            dear = role == "vision"
            c |= {"role": role, "at": round(free[lane], 2), "seconds": took, "tokens": [tokens_in, tokens_out], "tools": [],
                  "cost": round((tokens_in * (3 if dear else 1) + tokens_out * (15 if dear else 5)) / 1e6, 5)}
            free[lane] += took
        tl.coverage.seconds[stage] = round(max(free), 2)
        tl.coverage.cost_usd[stage] = round(sum(c["cost"] for c in calls), 5)
        return {"calls": calls}

    read = clocked("resolve", "vision", [{"for": "reading", "times": seconds(0, LAST)[::2], "answer": reading}])["calls"]
    looked = clocked("resolve", "vision", looks, 3, tl.coverage.seconds["resolve"])["calls"]
    tl.coverage.cost_usd["resolve"] = round(sum(c["cost"] for c in read + looked), 5)
    tl.coverage.seconds["speech"] = tl.coverage.cost_usd["speech"] = 0
    return {
        "speech": {"calls": []}, "vision": clocked("vision", "fast", scans(tl), 5), "resolve": {"calls": read + looked},
        "measure": clocked("measure", "vision", amounts, 4), "compose": clocked("compose", "vision", write)}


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
