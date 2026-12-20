"""One document with everything a screen needs. Screens never see engine types, and never decide anything.

web/src/lib/story.ts mirrors these types: change both together.
"""
from typing import Literal

from pydantic import BaseModel

from ..contracts import Quantity, Recipe
from . import corrections
from .audit import SLOT
from .contracts import Help, Item, Mention, Timeline
from .guide import LANGUAGES
from .numbers import count, kitchen, show, unit_name
from .reconcile import ALIASES, canonical
from .view import TimelineView

Status = Literal["sure", "check", "ask"]
# Only units that convert exactly. A cup or a spoon differs from kitchen to kitchen.
FAMILIES = ({"g": 1, "kg": 1000}, {"ml": 1, "litre": 1000}, {"tsp": 1, "tbsp": 3})
SECONDS = {"sec": 1, "min": 60, "hr": 3600}
LABELS = {"stir": "Stir", "heat": "Heat", "transfer": "Move", "state_change": "It changes"}


class Amount(BaseModel):
    low: float
    high: float
    unit: str


class Span(BaseModel):
    id: str
    start: float
    end: float


class Total(BaseModel):
    amounts: list[Amount] = []
    unknown: int = 0  # additions whose amount nobody knows yet


class IngredientLine(BaseModel):
    key: str
    name: str
    preparation: str | None = None
    optional: bool = False
    total: Total
    additions: list[str]


class Addition(BaseModel):
    id: str
    name: str | None
    start: float
    end: float
    moments: list[Span]
    pours: int = 1  # one addition can be tipped in several times
    amount: Amount | None = None
    source: str
    status: Status
    optional: bool = False
    step_id: str | None = None
    why: str
    note: str | None = None  # what does not add up
    quotes: list[str] = []
    frames: list[float] = []
    measured_against: str | None = None
    typical: Amount | None = None
    millilitres: Amount | None = None  # her own measure, if its size is saved
    search: str = ""  # every name a person might type


class Piece(BaseModel):
    """Step text in parts, so amounts can be tapped and scaled."""

    text: str = ""
    addition: str | None = None


class Timer(BaseModel):
    seconds: int
    label: str


class StoryStep(BaseModel):
    id: str
    title: str | None = None
    pieces: list[Piece]
    text: str
    look_for: str | None = None
    heat: str | None = None
    start: float
    end: float
    frame: float | None = None
    additions: list[str] = []
    timers: list[Timer] = []
    shots: list["FilmCut"] = []  # the part of the video that tells this step


class Chapter(BaseModel):
    kind: Literal["add", "action", "done", "gap"]
    start: float
    end: float
    label: str
    addition: str | None = None


class Option(BaseModel):
    value: str
    label: str
    start: float | None = None
    end: float | None = None


class StoryQuestion(BaseModel):
    id: str
    kind: str
    addition: str
    prompt: str
    effect: str
    start: float
    end: float
    options: list[Option] = []
    amounts: list[Amount] = []
    suggestion: Amount | None = None
    suggestion_label: str | None = None
    hers: str | None = None  # the same question in her language


class FilmCut(BaseModel):
    start: float
    end: float
    caption: str = ""


class Film(BaseModel):
    cuts: list[FilmCut]
    seconds: float
    left_out: int = 0


class LeftOut(BaseModel):
    id: str
    name: str
    why: str


class Glance(BaseModel):
    """What a cook wants to know before starting. Usual values are general knowledge, and say so."""

    minutes: int | None = None  # added up from the times she gives
    usual_minutes: tuple[int, int] | None = None
    serves: int | None = None  # she said it
    usual_serves: tuple[int, int] | None = None
    covers: str = "unclear"
    missing: str | None = None


class Tip(BaseModel):
    text: str
    quote: str
    start: float
    end: float
    step_id: str | None = None


class Waiting(BaseModel):
    """Stood ready on the counter, never seen going in."""

    name: str
    preparation: str | None = None
    frame: float


class Line(BaseModel):
    start: float
    end: float
    text: str


class Entry(BaseModel):
    n: int
    text: str


class History(BaseModel):
    applied: int = 0
    can_undo: bool = False
    can_redo: bool = False
    entries: list[Entry] = []


class Media(BaseModel):
    video: str | None = None
    frames: dict[str, str] = {}
    expires_in: int = 0


StoryStep.model_rebuild()


class Story(BaseModel):
    title: str
    version: int = 0
    duration: float
    mode: str
    read_only: str | None = None  # the reason, if it cannot be changed
    her_language: str | None = None
    reread: bool = False  # an earlier version of the engine made this, and the video is still here to read again
    trust: dict[str, int]
    glance: Glance = Glance()
    ingredients: list[IngredientLine]
    additions: list[Addition]
    left_out: list[LeftOut] = []
    waiting: list[Waiting] = []
    tools: list[str] = []
    tips: list[Tip] = []
    help: Help | None = None
    steps: list[StoryStep]
    chapters: list[Chapter] = []
    questions: list[StoryQuestion] = []
    films: dict[str, Film] = {}
    lines: list[Line] = []
    notes: list[str] = []
    history: History = History()
    media: Media = Media()


def _amount(q: Quantity | None) -> Amount | None:
    if not q or q.source == "unknown":
        return None
    q = kitchen(q)
    return Amount(low=q.low, high=q.high, unit=q.unit)


def total(quantities: list[Quantity]) -> Total:
    """Adds what can honestly be added. 2 tbsp and 1 cup stay side by side."""
    known: dict[str, list[float]] = {}
    unknown = sum(q.source == "unknown" for q in quantities)
    once = [a for a in map(_amount, quantities) if a]
    if len(once) == 1:  # the same words as in its step
        return Total(amounts=once, unknown=unknown)
    for q in quantities:
        if q.source == "unknown":
            continue
        q = kitchen(q)
        family = next((f for f in FAMILIES if q.unit in f), {q.unit: 1})
        small = min(family, key=family.get)
        row = known.setdefault(small, [0.0, 0.0])
        row[0] += q.low * family[q.unit]
        row[1] += q.high * family[q.unit]
    amounts = []
    for small, (low, high) in known.items():
        family = next((f for f in FAMILIES if small in f), {small: 1})
        unit = max((u for u, size in family.items() if low >= size), key=family.get, default=small)
        amounts.append(Amount(low=round(low / family[unit], 3), high=round(high / family[unit], 3), unit=unit))
    return Total(amounts=amounts, unknown=unknown)


def _lines(tl: Timeline) -> list[Line]:
    """Her words as readable subtitles, split where she pauses."""
    out: list[Line] = []
    for w in tl.words:
        last = out[-1] if out else None
        if last and w.start - last.end < 0.8 and len(last.text) < 60 and not last.text.endswith(("।", ".", "?")):
            last.end, last.text = max(last.end, w.end), f"{last.text} {w.text}"
        else:
            out.append(Line(start=w.start, end=w.end, text=w.text))
    return out


def _effect(steps: dict[str, int], item: Item, home: str | None, kind: str) -> str:
    where = f"step {steps[home]}" if home in steps else "the recipe"
    if kind == "was_it_added":
        return f"Yes keeps it in {where}. No takes it out."
    if kind == "which_one":
        return "Moves it to the right moment, in the recipe and the film."
    if kind == "what_was_this":
        return "Names it in the recipe. Unnamed, it is left out."
    return f"Fills the amount in {where}, the shopping list and the film."


def _history(tl: Timeline) -> History:
    entries = [Entry(n=n, text=corrections.describe(corrections.replay(tl, tl.log, n - 1), c))
               for n, c in enumerate(tl.log, 1)]
    return History(applied=tl.revision, can_undo=tl.revision > 0, can_redo=tl.revision < len(tl.log), entries=entries)


def _search(item: Item, said: dict[str, Mention]) -> str:
    name = canonical(item.name) or ""
    words = [item.name or "", name, *(a for a, n in ALIASES.items() if n == name),
             *(said[m].quote for m in item.mention_ids)]
    return " ".join(dict.fromkeys(" ".join(words).lower().split()))


def build(tl: Timeline, measures: dict[str, float] | None = None) -> Story:
    view, measures = TimelineView(tl), measures or {}
    live = view.state_at(tl.duration)
    asked = {q.item_id for q in tl.questions}
    home = {ref: sid for sid, (_, refs) in view.templates.items() for ref in refs}
    number = {s.id: n for n, s in enumerate(tl.steps, 1)}
    shown = live + [i for i in tl.items if i.id in asked and not i.included]

    def frames(item: Item) -> list[float]:
        picked = [f for f in view.evidence(item.id).frames if 0 <= f < tl.duration]
        return picked[:: max(1, -(-len(picked) // 4))][:4]

    def addition(i: Item) -> Addition:
        size = measures.get((i.quantity.unit or "").lower())
        status = "ask" if i.id in asked else "check" if not i.certain and not i.advised and (
            i.conflict or i.ambiguous_with or i.group == "unseen" or i.confidence < 0.75) else "sure"
        return Addition(
            id=i.id, name=i.name, start=i.start, end=i.end, amount=_amount(i.quantity), source=i.quantity.source,
            moments=[Span(id=f"{i.id}-{n}", start=a, end=b) for n, (a, b) in enumerate(view.moments(i))],
            pours=1 if i.placed else max(1, sum(view.events[e].end >= i.start for e in i.event_ids)),
            status=status, optional=i.polarity == "optional", step_id=home.get(i.id), why=view.explain(i.id),
            note=i.conflict, quotes=view.evidence(i.id).quotes, frames=frames(i), search=_search(i, view.mentions),
            measured_against=i.scale_reference if i.quantity.source == "seen" else None,
            typical=Amount(low=i.typical.low, high=i.typical.high, unit=i.typical.unit)
            if i.typical and i.quantity.source == "unknown" else None,
            millilitres=Amount(low=round(i.quantity.low * size), high=round(i.quantity.high * size), unit="ml")
            if size and i.quantity.source != "unknown" else None)

    prepared = {x.name: x.preparation for x in tl.laid} | {m.ingredient: m.gloss for m in tl.mentions if m.kind == "prep"} | tl.prepared

    def step_of(t: float) -> str | None:
        return next((s.id for s in reversed(tl.steps) if s.start <= t), tl.steps[0].id if tl.steps else None)

    heat = {step_of(m.start): m.gloss for m in reversed(tl.mentions) if m.kind == "heat"}
    groups: dict[tuple[str, bool], list[Item]] = {}
    for i in live:
        groups.setdefault((canonical(i.name) or i.name, i.polarity == "optional"), []).append(i)
    ingredients = [IngredientLine(key=f"{key}{'-optional' if optional else ''}", name=rows[0].name, optional=optional, preparation=prepared.get(key),
                                  total=total([i.quantity for i in rows]), additions=[i.id for i in rows])
                   for (key, optional), rows in groups.items()]

    shots = view.shots()

    def step(s) -> StoryStep:
        template, refs = view.templates[s.id]
        pieces, at, timers, names = [], 0, [], set()
        for m in SLOT.finditer(template):
            if m.start() > at:
                pieces.append(Piece(text=template[at:m.start()]))
            kind, ref = m.groups()
            if kind == "item":
                text, name = view.text(m.group()), view.items[ref].name
                # "1 litre milk, then milk" reads like a mistake
                pieces.append(Piece(text=f"more {text}" if name in names and text == name else text, addition=ref))
                names.add(name)
            else:
                heard = view.mentions[ref].heard
                pieces.append(Piece(text=show(heard)))
                if heard.unit in SECONDS:
                    timers.append(Timer(seconds=round(heard.low * SECONDS[heard.unit]), label=show(heard)))
            at = m.end()
        if at < len(template):
            pieces.append(Piece(text=template[at:]))
        return StoryStep(id=s.id, title=s.title, pieces=pieces, text="".join(p.text for p in pieces), look_for=s.look_for, heat=s.heat or heat.get(s.id),
                         start=s.start, end=s.end, frame=s.reference_frame, additions=refs, timers=timers,
                         shots=[FilmCut(start=c.start, end=c.end, caption=c.caption) for c in shots.get(s.id, [])])

    def question(q) -> StoryQuestion:
        item, options = view.items[q.item_id], []
        if q.kind == "which_one":
            options = [Option(value=e, label=f"Moment {n}", start=view.events[e].start, end=view.events[e].end)
                       for n, e in enumerate(q.options, 1)]
        elif q.kind == "same_or_more":
            options = [Option(value="part", label="Part of it"), Option(value="extra", label="Extra")]
        else:
            options = [Option(value=o, label=o) for o in q.options]
        return StoryQuestion(
            id=q.id, kind=q.kind, addition=q.item_id, prompt=q.prompt, start=q.start, end=q.end, options=options,
            hers=tl.asked[q.id].hers if q.id in tl.asked and tl.asked[q.id].english == q.prompt else None,
            effect=_effect(number, item, home.get(q.item_id), q.kind), amounts=[_amount(a) for a in q.amounts],
            suggestion=_amount(q.suggestion),
            suggestion_label=None if not q.suggestion else "She usually means" if q.suggestion.source == "confirmed"
            else "It sounded like")

    chapters = [Chapter(kind="add", start=a, end=b, label=i.name or "Unknown ingredient", addition=i.id)
                for i in shown for a, b in view.moments(i)]
    chapters += [Chapter(kind="action", start=e.start, end=e.end,
                         label=LABELS[e.kind]) for e in tl.events if e.kind != "add"]
    chapters += [Chapter(kind="done", start=m.start, end=m.end, label="Her sign that it is ready")
                 for m in tl.mentions if m.kind == "doneness"]
    chapters += [Chapter(kind="gap", start=g.start, end=g.end, label=g.reason) for g in view.gaps()]

    left_out = []
    for i in tl.items:
        if i.included or not i.name or i.id in asked:
            continue
        why = ("Someone said it was not added." if i.rejected else "She said not to add it." if i.polarity == "not_added"
               else "It only looked like this for a moment.")
        left_out.append(LeftOut(id=i.id, name=i.name, why=why))

    steps, used, kit = [step(s) for s in tl.steps], {canonical(i.name) for i in shown}, tl.help
    said = [count(m.quote) for m in tl.mentions if m.kind == "serves"]
    cooking = sum(t.seconds for s in steps for t in s.timers)
    glance = Glance(
        minutes=round(cooking / 60) or None, serves=next((n for n in said if n), None),
        usual_minutes=(kit.minutes_low, kit.minutes_high) if kit and kit.minutes_low else None,
        usual_serves=(kit.serves_low, kit.serves_high) if kit and kit.serves_low else None,
        covers=kit.covers if kit else "unclear", missing=kit.missing if kit else None)
    kinds = {t.split()[-1] for t in tl.tools}  # "deep frying pan" says more than her "pan"
    tools = tl.tools + [m.gloss.lower() for m in tl.mentions if m.kind == "tool" and m.gloss.split()[-1].lower() not in kinds]

    films = {}
    for name, preset in (("short", "compact"), ("additions", "ingredients"), ("doneness", "doneness")):
        e = view.edit_list(preset)
        films[name] = Film(cuts=[FilmCut(start=c.start, end=c.end, caption=c.caption) for c in e.cuts],
                           seconds=e.seconds, left_out=e.left_out)
    sources = [i.quantity.source for i in live]
    return Story(
        title=tl.title, duration=tl.duration, mode=tl.mode, her_language=LANGUAGES[tl.her_language][0] if tl.her_language else None,
        trust={k: sources.count(k) for k in ("heard", "seen", "confirmed", "unknown")} | {"open": len(tl.questions)},
        ingredients=ingredients, additions=[addition(i) for i in shown], left_out=left_out,
        glance=glance, tools=list(dict.fromkeys(tools)), help=kit,
        waiting=[Waiting(name=x.name, preparation=x.preparation, frame=x.frame) for x in tl.laid if x.name not in used],
        tips=[Tip(text=m.gloss, quote=m.quote, start=m.start, end=m.end, step_id=step_of(m.start))
              for m in tl.mentions if m.kind == "tip"],
        steps=steps, chapters=sorted(chapters, key=lambda c: (c.start, c.end, c.label)),
        questions=[question(q) for q in tl.questions], films=films, lines=_lines(tl), notes=[],
        history=_history(tl))


def from_recipe(recipe: Recipe, reason: str) -> Story:
    """When the timeline is gone, the saved recipe can still be read and cooked from."""
    return Story(
        title=recipe.title, duration=max((s.end for s in recipe.steps), default=0), mode="recipe_only", read_only=reason,
        trust={k: sum(i.quantity.source == k for i in recipe.ingredients)
               for k in ("heard", "seen", "confirmed", "unknown")} | {"open": 0},
        ingredients=[IngredientLine(key=str(n), name=i.name, total=total([i.quantity]), additions=[f"r{n}"])
                     for n, i in enumerate(recipe.ingredients)],
        additions=[Addition(id=f"r{n}", name=i.name, start=0, end=0, moments=[], amount=_amount(i.quantity),
                            source=i.quantity.source, status="sure", why="The details for this amount are no longer kept.",
                            search=i.name.lower()) for n, i in enumerate(recipe.ingredients)],
        steps=[StoryStep(id=s.id, pieces=[Piece(text=s.instruction)], text=s.instruction, look_for=s.look_for,
                         start=s.start, end=s.end, frame=s.reference_frame) for s in recipe.steps])


def clean_unit(unit: str) -> str:
    """`Chammach` becomes spoon, and her own measures stay as written."""
    unit = " ".join(unit.lower().split())
    return (unit_name(unit) or unit) if " " not in unit else unit
