"""What the writer may say, and the check that it said nothing else."""
import re
from fractions import Fraction

from pydantic import BaseModel

from ..contracts import Quantity, Word
from .align import spans, whole
from .contracts import Doing, Event, Item, Mention, RawRecipe, RawStep, Timeline, WrittenStep
from .numbers import figures, kitchen, show

SLOT = re.compile(r"\{(item|time):([a-z]\d+)\}")
SENTENCE = re.compile(r"[^.!?]+[.!?]*\s*")


class StepPlan(BaseModel):
    """One step the writer must write, with everything it is allowed to use."""

    id: str
    start: float
    end: float
    reference_frame: float | None
    spoken: str = ""
    item_ids: list[str] = []
    time_ids: list[str] = []
    doneness: list[str] = []
    draft: str = ""
    title: str | None = None
    heat: str | None = None
    look_for: str | None = None
    film: tuple[float, float] | None = None
    numbers: set[Fraction] = set()


def plan_steps(doings: list[Doing], words: list[Word], mentions: list[Mention], events: list[Event], items: list[Item],
               duration: float, last_frame: float) -> list[StepPlan]:
    """One plan per step that was read: its own part of the video, its foods, and everything she said about it."""
    live, said = [i for i in items if i.included], {m.id: m for m in mentions}
    parts, plans = spans(doings, words, events, duration), []
    owner = {ref: i.id for i in live for ref in (*i.mention_ids, *i.event_ids)}
    placed: set[str] = set()
    for n, (d, (start, end)) in enumerate(zip(doings, parts), 1):
        refs = [next((owner[r] for r in pair if r in owner), None) for pair in d.foods]
        mine = [i for i in dict.fromkeys(refs) if i and i not in placed]
        placed.update(mine)
        heard = words[d.words[0]:d.words[1] + 1] if d.words else [w for w in words if start <= w.start < end]
        film = whole(words, d.film, start, end) if d.film else None
        plans.append(StepPlan(
            id=f"s{n}", start=start, end=end, reference_frame=min(end, last_frame), spoken=" ".join(w.text for w in heard),
            item_ids=mine, time_ids=[t for t in d.times if t in said], title=d.title, heat=d.heat, look_for=d.look_for,
            film=film if film and film[1] > film[0] else None, draft=_slots(d.text, [r if r in mine else None for r in refs]),
            numbers=figures(" ".join(w.text for w in heard), spoken=True) - {
                Fraction(i.quantity.low) for i in live if i.id in mine and i.quantity.source == "heard"}))
    if not plans and live:
        plans.append(StepPlan(id="s1", start=min(i.start for i in live), end=max(i.end for i in live),
                              reference_frame=None))
    for i in live:  # found by the agent, or said outside any step
        if plans and i.id not in placed:
            next((p for p in reversed(plans) if p.start <= i.start), plans[0]).item_ids.append(i.id)
    return plans


def _slots(text: str, refs: list[str | None]) -> str:
    """The reader's {1} becomes {item:i3}. A number that points nowhere is taken out of the sentence."""
    for n, ref in enumerate(refs, 1):
        text = text.replace(f"{{{n}}}", f"{{item:{ref}}}" if ref else "{item:x0}")
    return without(re.sub(r"\{\d+\}", "{item:x0}", text), {"x0"})


def without(text: str, gone: set[str]) -> str:
    """The same text with some foods taken out. A sentence that was only about them goes with them."""
    out = []
    for sentence in SENTENCE.findall(text):
        refs = [ref for kind, ref in SLOT.findall(sentence) if kind == "item"]
        if not gone & set(refs):
            out.append(sentence)
            continue
        if set(refs) <= gone:
            continue
        for ref in gone & set(refs):
            slot = re.escape(f"{{item:{ref}}}")
            sentence = re.sub(rf",? and {slot}(?=[ ,.])|, {slot}|{slot},? and |{slot}, |{slot} ?", "", sentence, count=1)
        out.append(sentence)
    return "".join(out).strip()


def faults(step: RawStep, plan: StepPlan) -> list[str]:
    problems = []
    for field in (step.text, step.look_for or ""):
        bare = SLOT.sub(" ", field)
        if "{" in bare or "}" in bare or figures(bare) - plan.numbers:
            problems.append("write amounts and times only as {item:..} or {time:..}, and no number she did not say")
    used = SLOT.findall(step.text)
    if sorted(ref for kind, ref in used if kind == "item") != sorted(plan.item_ids):
        problems.append(f"use each of these once and no other item: {plan.item_ids or 'none'}")
    if {ref for kind, ref in used if kind == "time"} - set(plan.time_ids):
        problems.append("unknown time")
    if SLOT.search(step.look_for or ""):
        problems.append("look_for cannot hold placeholders")
    if step.look_for and not plan.look_for:
        problems.append("she gave no sign here, leave look_for empty")
    if not step.text.strip():
        problems.append("text is empty")
    return [f"step {step.id}: {p}" for p in dict.fromkeys(problems)]


def audit(raw: RawRecipe, plans: list[StepPlan]) -> list[str]:
    if [s.id for s in raw.steps] != [p.id for p in plans]:
        return [f"return exactly these step ids in this order: {', '.join(p.id for p in plans)}"]
    return [problem for step, plan in zip(raw.steps, plans) for problem in faults(step, plan)]


def plain_text(item_ids: list[str], time_ids: list[str] = ()) -> str:
    """Sentences built by code, for anything the writer left out or a correction added."""
    return " ".join([f"Add {{item:{i}}}." for i in item_ids] + [f"Cook for {{time:{t}}}." for t in time_ids])


def draft(plan: StepPlan) -> RawStep:
    """The step as it was read, made to pass: every food once, no number she did not say."""
    kept, seen = [], set()
    for sentence in SENTENCE.findall(plan.draft):
        refs = {ref for kind, ref in SLOT.findall(sentence) if kind == "item"}
        if not figures(SLOT.sub(" ", sentence)) - plan.numbers and not refs & seen:
            kept.append(sentence)
            seen |= refs
    text = " ".join([p for p in ("".join(kept).strip(), plain_text([i for i in plan.item_ids if i not in seen])) if p])
    look = plan.look_for if plan.look_for and not figures(plan.look_for) - plan.numbers else None
    return RawStep(id=plan.id, text=text or f"{plan.title or 'Carry on as before'}.", look_for=look)


def written(raw: RawRecipe, plans: list[StepPlan]) -> list[WrittenStep]:
    return [WrittenStep(id=p.id, text=s.text.strip(), look_for=(s.look_for or "").strip() or None, start=p.start,
                        end=p.end, reference_frame=p.reference_frame, title=p.title, heat=p.heat, film=p.film)
            for s, p in zip(raw.steps, plans)]


def phrase(item: Item) -> str:
    q = kitchen(item.quantity)
    amount, name = "", item.name
    if q.source != "unknown":
        amount = f"{'about ' if q.source == 'seen' else ''}{show(q).removesuffix(' pieces')} "
        name = several(name) if q.unit == "pieces" and q.high > 1 or q.unit != "pieces" and name.split()[-1] in COUNTED else name
    return f"{amount}{name}{' (optional)' if item.polarity == 'optional' else ''}"


COUNTED = {"peanut", "cashew", "almond", "raisin", "pistachio", "walnut", "pea", "lentil", "clove", "chickpea"}


def several(name: str) -> str:
    """4 green chillies, 10 curry leaves. Mirrored by web/src/lib/story.ts."""
    for one, many in (("leaf", "leaves"), ("chilli", "chillies"), ("tomato", "tomatoes"), ("potato", "potatoes")):
        if name.endswith(one):
            return name.removesuffix(one) + many
    return name if name.endswith("s") else f"{name}s"


def problems(tl: Timeline) -> list[str]:
    """The promises from the plan, checked on a finished timeline."""
    out = []
    base, said = tl.base_items if tl.log else tl.items, figures(" ".join(w.text for w in tl.words), spoken=True)
    for ids, expected, label in (
        ([x for i in base for x in i.mention_ids], [m.id for m in tl.mentions if m.kind == "ingredient"], "mention"),
        ([x for i in base for x in i.event_ids], [e.id for e in tl.events if e.kind == "add"], "event"),
    ):
        if sorted(ids) != sorted(expected):
            out.append(f"{label}s are not each in exactly one item")
    for i in tl.items:
        if not supported(i, tl):
            out.append(f"{i.id}: amount has no evidence")
        if not 0 <= i.start <= i.end <= tl.duration:
            out.append(f"{i.id}: time is outside the video")
    for s in tl.steps:
        if not 0 <= s.start <= s.end <= tl.duration:
            out.append(f"{s.id}: time is outside the video")
        if figures(SLOT.sub(" ", f"{s.text} {s.look_for or ''}")) - said:
            out.append(f"{s.id}: text holds a number she did not say")
    return out


def supported(item: Item, tl: Timeline) -> bool:
    q = item.quantity
    if q.source == "unknown":
        return True
    if q.source == "heard":
        return any(m.id in item.mention_ids and m.heard == q for m in tl.mentions)
    if q.source == "seen":
        return bool(item.event_ids and item.evidence_frames and item.scale_reference)
    return any(c.op == "set_amount" and (c.low, c.high, c.unit) == (q.low, q.high, q.unit)
               for c in tl.log[:tl.revision])


def enforce(tl: Timeline) -> Timeline:
    """Last gate before publishing. An amount that cannot be traced is removed, not shipped."""
    tl = tl.model_copy(deep=True)
    for item in [*tl.items, *tl.base_items]:
        if not supported(item, tl):
            item.quantity, item.doubt = Quantity(source="unknown"), None
    said = figures(" ".join(w.text for w in tl.words), spoken=True)
    for s in tl.steps:  # a stray number costs its sentence, never the recipe
        def clean(text: str) -> str:
            return "".join(x for x in SENTENCE.findall(text) if not figures(SLOT.sub(" ", x)) - said).strip()
        s.text, s.look_for = clean(s.text) or f"{s.title or 'Carry on as before'}.", clean(s.look_for or "") or None
    left = problems(tl)
    if left:
        raise ValueError("timeline failed its checks: " + "; ".join(left))
    return tl
