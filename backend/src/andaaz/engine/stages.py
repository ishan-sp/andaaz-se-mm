"""The stages, in order. Each saves its result, so a retry never pays for the same work twice."""
import hashlib
import json
import logging
import time
from collections.abc import Callable
from contextlib import closing
from dataclasses import dataclass, field

from botocore.exceptions import ClientError

from ..agents.models import FAST_DEFAULT, VISION_DEFAULT
from ..contracts import Quantity, StepSpan, Word
from ..transcript import frame_name, parse_words
from . import audit, making, questions, signals
from .annotate import annotate
from .compose import compose, typical
from .contracts import Coverage, Event, Gap, Item, Laid, Mention, Moment, Rejected, Timeline
from .guide import kitchen_help, spread
from .index import FrameIndex
from .investigate import investigate
from .llm import EMBED_MODEL, Models
from .measure import measure
from .observe import build_index, index_times, observe
from .reconcile import reconcile
from .view import TimelineView

log = logging.getLogger(__name__)
ENGINE = "2.2"  # change this when a stage would answer differently, so old results are not reused
# Dollars per stage. Together they are the most one run can cost.
CAPS = {"speech": 0.25, "vision": 0.85, "resolve": 0.40, "measure": 0.60, "compose": 0.40}


class Files:
    """One recipe's files in S3, with a folder for this exact source, engine version and set of models."""

    def __init__(self, s3, bucket: str, event: dict):
        self.s3, self.bucket = s3, bucket
        self.base = f"work/{event['sub']}/{event['recipeId']}"
        key = "|".join((event["prepared"]["source"], ENGINE, FAST_DEFAULT, VISION_DEFAULT, EMBED_MODEL,
                        ",".join(sorted(event["languages"])), event["title"]))
        self.run = f"engine/{hashlib.sha256(key.encode()).hexdigest()[:16]}"
        self._frames: dict[float, bytes] = {}

    def read(self, name: str) -> bytes | None:
        try:
            with closing(self.s3.get_object(Bucket=self.bucket, Key=f"{self.base}/{name}")["Body"]) as body:
                return body.read()
        except ClientError as exc:
            if exc.response["Error"]["Code"] in ("NoSuchKey", "404"):
                return None
            raise

    def write(self, name: str, data: bytes) -> None:
        self.s3.put_object(Bucket=self.bucket, Key=f"{self.base}/{name}", Body=data)

    def load(self, stage: str) -> dict | None:
        data = self.read(f"{self.run}/{stage}.json")
        return json.loads(data) if data else None

    def frame(self, t: float) -> bytes:
        if t not in self._frames:
            data = self.read(f"frames/{frame_name(t)}")
            if data is None:
                raise FileNotFoundError(frame_name(t))
            self._frames[t] = data
        return self._frames[t]


@dataclass
class Run:
    files: Files
    event: dict
    seconds_left: Callable[[], float] = lambda: 1e9
    measures: dict[str, float] = field(default_factory=dict)
    usual: Callable[[str, str], Quantity | None] = lambda quote, name: None
    models: Callable[..., Models] = Models

    @property
    def duration(self) -> float:
        return float(self.event["prepared"]["duration"])

    @property
    def last_frame(self) -> float:
        return (int(self.event["prepared"]["frames"]) - 1) / 2

    def words(self) -> list[Word]:
        data = self.files.read(f"{self.files.run}/transcript.json")
        return parse_words(json.loads(data)) if data else []


def _stage(name: str):
    """Skips finished work, then saves the result with what it cost."""
    def wrap(fn):
        def run(ctx: Run) -> dict:
            saved = ctx.files.load(name)
            if saved is not None:
                return saved
            models, began = ctx.models(CAPS[name], ctx.seconds_left), time.monotonic()
            result = fn(ctx, models)
            result["cost_usd"] = round(models.budget.spent, 5)
            result["seconds"] = round(time.monotonic() - began, 2)
            result["calls"] = models.calls
            ctx.files.write(f"{ctx.files.run}/{name}.json", json.dumps(result, ensure_ascii=False).encode())
            log.warning(json.dumps({"stage": name, "recipeId": ctx.event["recipeId"], "cost_usd": result["cost_usd"],
                                    "seconds": result["seconds"]}))  # warning level, or Lambda hides it
            return result
        return run
    return wrap


def _dump(rows) -> list[dict]:
    return [r.model_dump(mode="json") for r in rows]


def _read(cls, rows) -> list:
    return [cls.model_validate(r) for r in rows]


@_stage("speech")
def speech(ctx: Run, models) -> dict:
    words = ctx.words()
    steps, mentions, gaps = annotate(words, ctx.duration, models) if words else ([], [], [])
    return {"steps": _dump(steps), "mentions": _dump(mentions), "gaps": _dump(gaps)}


@_stage("vision")
def vision(ctx: Run, models) -> dict:
    sig = json.loads(ctx.files.read("signals.json"))
    events, gaps = observe(ctx.files.frame, ctx.duration, ctx.last_frame, sig, models, ctx.event["title"])
    index = build_index(ctx.files.frame, index_times(ctx.last_frame), models)
    ctx.files.write(f"{ctx.files.run}/index.npz", index.dump())
    return {"events": _dump(events), "gaps": _dump(gaps), "silences": signals.silences(sig),
            "indexed": len(index.times)}


@_stage("resolve")
def resolve(ctx: Run, models) -> dict:
    said, seen = ctx.files.load("speech"), ctx.files.load("vision")
    if said is None and seen is None:
        raise RuntimeError("neither the speech nor the video could be read")
    mentions, events = _read(Mention, (said or {}).get("mentions", [])), _read(Event, (seen or {}).get("events", []))
    if not any(e.kind == "add" for e in events) and not any(m.kind == "ingredient" for m in mentions):
        raise Rejected("We couldn't find any cooking in this video.")
    items, notes, laid, tools = reconcile(mentions, events), [], [], []
    if seen:
        data = ctx.files.read(f"{ctx.files.run}/index.npz")
        items, events, notes = investigate(items, ctx.words(), mentions, events, ctx.files.frame, ctx.last_frame,
                                           FrameIndex.load(data) if data else None, models, ctx.event["title"])
        laid, tools = spread(ctx.files.frame, events, ctx.last_frame, ctx.event["title"], models)
    return {"items": _dump(items), "events": _dump(events), "notes": notes, "laid": _dump(laid), "tools": tools}


@_stage("measure")
def amounts(ctx: Run, models) -> dict:
    got, said = ctx.files.load("resolve"), ctx.files.load("speech") or {}
    items, notes = measure(_read(Item, got["items"]), _read(Mention, said.get("mentions", [])),
                           _read(Event, got["events"]), ctx.files.frame, ctx.last_frame, ctx.measures, ctx.usual,
                           models)
    return {"items": _dump(items), "notes": notes}


@_stage("compose")
def write(ctx: Run, models) -> dict:
    began = time.monotonic()
    said, seen = ctx.files.load("speech"), ctx.files.load("vision")
    got, measured = ctx.files.load("resolve"), ctx.files.load("measure")
    words, mentions = ctx.words(), _read(Mention, (said or {}).get("mentions", []))
    events, items = _read(Event, got["events"]), _read(Item, measured["items"])
    plans = audit.plan_steps(_read(StepSpan, (said or {}).get("steps", [])), words, mentions, events, items,
                             ctx.duration, ctx.last_frame)
    raw, notes = compose(ctx.event["title"], plans, items, mentions, models)
    typical(raw, items)
    laid = _read(Laid, got.get("laid", []))
    parts = {k: p for k, p in (("speech", said), ("vision", seen), ("resolve", got), ("measure", measured)) if p}
    gaps = [Gap.model_validate(g) for p in (said, seen) if p for g in p["gaps"]]
    notes = [*got["notes"], *measured["notes"], *notes]
    if said is None:
        notes.append("The speech could not be read, so this comes from the video alone.")
    if seen is None:
        notes.append("The video could not be read, so this comes from the speech alone.")
    tl = audit.enforce(Timeline(
        title=ctx.event["title"], duration=ctx.duration, words=words, mentions=mentions, events=events, items=items,
        mode="visual_only" if not mentions else "full" if events else "speech_only",
        silences=(seen or {}).get("silences", []), steps=audit.written(raw, plans),
        questions=questions.build(items, events, laid), laid=laid, tools=got.get("tools", []),
        coverage=Coverage(partial=bool(gaps) or said is None or seen is None, gaps=gaps, notes=notes,
                          cost_usd={k: p["cost_usd"] for k, p in parts.items()}
                          | {"compose": round(models.budget.spent, 5)},
                          seconds={k: p["seconds"] for k, p in parts.items()})))
    tl.help = kitchen_help(tl.title, [(s.id, s.instruction) for s in TimelineView(tl).steps().values()], tl.items,
                           laid, " ".join(w.text for w in words[-60:]), models) if tl.steps else None
    tl.coverage.cost_usd["compose"] = round(models.budget.spent, 5)
    tl.coverage.seconds["compose"] = round(time.monotonic() - began, 2)
    ctx.files.write("timeline.json", tl.model_dump_json().encode())
    keep_making(ctx, tl, parts | {"compose": {"calls": models.calls, "seconds": tl.coverage.seconds["compose"],
                                              "cost_usd": tl.coverage.cost_usd["compose"]}})
    return {"mode": tl.mode, "partial": tl.coverage.partial}


def keep_making(ctx: Run, tl: Timeline, parts: dict[str, dict]) -> None:
    """Saves how this recipe was made, next to it. It is for showing, so it may never fail the recipe."""
    try:
        data = ctx.files.read(f"{ctx.files.run}/index.npz")
        sig = json.loads(ctx.files.read("signals.json") or b"{}")
        made = making.build(tl, sig, parts, FrameIndex.load(data) if data else None, ctx.measures)
        picture, made["frames"] = making.storyboard(ctx.files.frame, making.frame_times(made, ctx.last_frame))
        ctx.files.write("making.jpg", picture)
        ctx.files.write("making.json", json.dumps(made, ensure_ascii=False).encode())
    except Exception as exc:
        log.warning("how it was made was not kept: %s", type(exc).__name__)


ORDER = {"speech": speech, "vision": vision, "resolve": resolve, "measure": amounts, "compose": write}


def load_timeline(files: Files) -> Timeline | None:
    data = files.read("timeline.json")
    return Timeline.model_validate_json(data) if data else None


def run_all(ctx: Run) -> Timeline:
    """Every stage in one process, for AgentCore and tests. Step Functions runs them one by one."""
    for name, stage in ORDER.items():
        try:
            stage(ctx)
        except Exception:
            if name not in ("speech", "vision"):  # either one of these two may be missing
                raise
            log.warning("%s stage failed", name)
    return load_timeline(ctx.files)


def search(view: TimelineView, index: FrameIndex, query: str, models, k: int = 6) -> list[Moment]:
    """Find moments by description, such as "golden carrots". One embedding call."""
    return [view.at(t).model_copy(update={"score": round(s, 4)})
            for t, s in index.search(models.embed(text=query), k)]
