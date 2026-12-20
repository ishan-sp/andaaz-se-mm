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
from ..contracts import Quantity, Word
from ..transcript import frame_name, parse_words
from . import audit, compose as writing, guide, making, measure as judging, questions, read as reading, scan as watching, signals
from .align import align
from .compose import compose, typical
from .contracts import Coverage, Doing, Event, Gap, Item, Laid, Mention, Pour, Rejected, Timeline
from .guide import in_her_language, kitchen_help, language_of
from .index import FrameIndex, build_index, index_times
from .llm import EMBED_MODEL, Models
from .measure import measure
from .read import read, sentences
from .reconcile import reconcile
from .scan import scan
from .settle import settle
from .view import TimelineView

log = logging.getLogger(__name__)
ENGINE = "3.1"  # change this when a stage would answer differently, so old results are not reused
# A changed prompt is a different engine too, and nobody has to remember to say so.
PROMPTS = hashlib.sha256("".join((reading.PROMPT, watching.PROMPT, watching.CLOSE, judging.PROMPT, writing.PROMPT)).encode()).hexdigest()[:8]
# Dollars per stage, kept across retries. Together with Transcribe they keep the longest video under four dollars.
CAPS = {"speech": 0.01, "vision": 0.75, "resolve": 1.60, "measure": 0.40, "compose": 0.40}


class Files:
    """One recipe's files in S3, with a folder for this exact source, engine version and set of models."""

    def __init__(self, s3, bucket: str, event: dict):
        self.s3, self.bucket = s3, bucket
        self.base = f"work/{event['sub']}/{event['recipeId']}"
        key = "|".join((event["prepared"]["source"], ENGINE, PROMPTS, FAST_DEFAULT, VISION_DEFAULT, EMBED_MODEL,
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
            ledger = f"{ctx.files.run}/{name}.spent"
            before = float(ctx.files.read(ledger) or 0)  # what a failed attempt already cost
            models, began = ctx.models(CAPS[name] - before, ctx.seconds_left), time.monotonic()
            try:
                result = fn(ctx, models)
            except Exception:
                if models.budget.spent:
                    ctx.files.write(ledger, f"{before + models.budget.spent:.5f}".encode())
                raise
            result["cost_usd"] = round(before + models.budget.spent, 5)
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
    """Her words, cut into the sentences everything else is lined up with. No model needed."""
    return {"sentences": sentences(ctx.words())}


@_stage("vision")
def vision(ctx: Run, models) -> dict:
    """Finds every moment something goes in, by a watcher who is told nothing, and makes every second searchable for
    the ask box."""
    try:
        pours, unseen = scan(ctx.files.frame, ctx.last_frame, models)
    except Exception as exc:
        log.warning("scan failed: %s", type(exc).__name__)
        pours, unseen = [], []  # the reading still has the pictures
    sig = json.loads(ctx.files.read("signals.json"))
    index = build_index(ctx.files.frame, index_times(ctx.last_frame), models)
    ctx.files.write(f"{ctx.files.run}/index.npz", index.dump())
    dark = [Gap(start=min(a, ctx.duration), end=min(b, ctx.duration), reason="Too dark to see.") for a, b in signals.dark_spans(sig)]
    return {"pours": _dump(pours), "gaps": _dump([*dark, *unseen]), "silences": signals.silences(sig), "indexed": len(index.times)}


@_stage("resolve")
def resolve(ctx: Run, models) -> dict:
    """Reads words and pictures together with the pours that were seen, then looks closer wherever a food has no pour."""
    words, title = ctx.words(), ctx.event["title"]
    pours = _read(Pour, (ctx.files.load("vision") or {}).get("pours", []))
    drafts = f"{ctx.files.run}/reading.json"
    parts, gaps = read(words, pours, ctx.files.frame, ctx.last_frame, title, models, json.loads(ctx.files.read(drafts) or b"[]"),
                       lambda rows: ctx.files.write(drafts, json.dumps(rows, ensure_ascii=False).encode()))
    doings, mentions, seen, laid, tools = align(parts, words, pours, ctx.duration, ctx.last_frame)
    if not any(e.kind == "add" for e in seen) and not any(m.kind == "ingredient" for m in mentions):
        raise Rejected("We couldn't find any cooking in this video.")
    events, notes = settle([f for d in doings for f in d.foods], mentions, seen, pours, ctx.files.frame, ctx.last_frame, models)
    for d in doings:  # a food found by the closer look gets its moment in the step as well
        found = {e.mention_id: e.id for e in events if e.kind == "add" and e.mention_id}
        d.foods = [(m, e or found.get(m)) for m, e in d.foods]
    return {"doings": _dump(doings), "mentions": _dump(mentions), "read": _dump(seen), "items": _dump(reconcile(mentions, events)),
            "events": _dump(events), "gaps": _dump(gaps), "notes": notes, "laid": _dump(laid), "tools": tools}


@_stage("measure")
def amounts(ctx: Run, models) -> dict:
    got = ctx.files.load("resolve")
    items, notes = measure(_read(Item, got["items"]), _read(Mention, got["mentions"]),
                           _read(Event, got["events"]), ctx.files.frame, ctx.last_frame, ctx.measures, ctx.usual,
                           models)
    return {"items": _dump(items), "notes": notes}


@_stage("compose")
def write(ctx: Run, models) -> dict:
    began = time.monotonic()
    said, seen = ctx.files.load("speech"), ctx.files.load("vision")
    got, measured = ctx.files.load("resolve"), ctx.files.load("measure")
    words, mentions = ctx.words(), _read(Mention, got["mentions"])
    events, items = _read(Event, got["events"]), _read(Item, measured["items"])
    plans = audit.plan_steps(_read(Doing, got["doings"]), words, mentions, events, items, ctx.duration, ctx.last_frame)
    raw, wrote = compose(ctx.event["title"], plans, items, mentions, models)
    typical(raw, items)
    laid = _read(Laid, got["laid"])
    parts = {k: p for k, p in (("speech", said), ("vision", seen), ("resolve", got), ("measure", measured)) if p}
    gaps = [Gap.model_validate(g) for p in (seen, got) if p for g in p["gaps"]]
    heard = ctx.event["prepared"].get("hasAudio")
    notes = ["The speech could not be read, so this comes from the video alone."] if said is None and heard else []
    tl = audit.enforce(Timeline(
        title=ctx.event["title"], duration=ctx.duration, words=words, mentions=mentions, events=events, items=items,
        mode="visual_only" if not mentions else "full" if events else "speech_only",
        silences=(seen or {}).get("silences", []), prepared={k: v for d in got["doings"] for k, v in d["prepared"] if k}, steps=audit.written(raw, plans),
        questions=questions.build(items, events, laid), laid=laid, tools=got["tools"],
        coverage=Coverage(partial=bool(gaps) or bool(notes), gaps=gaps, notes=notes,
                          cost_usd={k: p["cost_usd"] for k, p in parts.items()}
                          | {"compose": round(models.budget.spent, 5)},
                          seconds={k: p["seconds"] for k, p in parts.items()})))
    tl.help = kitchen_help(tl.title, [(s.id, s.instruction) for s in TimelineView(tl).steps().values()], tl.items,
                           laid, " ".join(w.text for w in words[-60:]), models) if tl.steps else None
    tl.her_language = language_of(words, ctx.event["languages"])
    tl.asked = in_her_language(tl.questions, tl.her_language, models)
    tl.coverage.cost_usd["compose"] = round(models.budget.spent, 5)
    tl.coverage.seconds["compose"] = round(time.monotonic() - began, 2)
    ctx.files.write("timeline.json", tl.model_dump_json().encode())
    keep_making(ctx, tl, parts | {"compose": {"calls": models.calls, "seconds": tl.coverage.seconds["compose"],
                                              "cost_usd": tl.coverage.cost_usd["compose"], "notes": wrote}})
    return {"mode": tl.mode, "partial": tl.coverage.partial}


def keep_making(ctx: Run, tl: Timeline, parts: dict[str, dict]) -> None:
    """Saves how this recipe was made, next to it. It is for showing, so it may never fail the recipe."""
    try:
        data = ctx.files.read(f"{ctx.files.run}/index.npz")
        sig = json.loads(ctx.files.read("signals.json") or b"{}")
        made = making.build(tl, sig, parts, FrameIndex.load(data) if data else None, ctx.measures)
        picture, made["frames"] = making.storyboard(ctx.files.frame, making.frame_times(made, ctx.last_frame))
        if data:
            ctx.files.write("index.npz", data)  # where the ask box can find it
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

