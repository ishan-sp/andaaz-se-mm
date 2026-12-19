"""What the writer may say, and the check that it said nothing else."""
import re

from pydantic import BaseModel

from ..contracts import Quantity, StepSpan, Word
from .contracts import Event, Item, Mention, RawRecipe, Timeline, WrittenStep
from .numbers import has_number, kitchen, show

SLOT = re.compile(r"\{(item|time):([a-z]\d+)\}")
STEP_BREAK_S = 8.0
VERBS = {"stir": "Stir.", "heat": "Keep it on the heat.", "transfer": "Move it across as shown.",
         "state_change": "Cook until it looks like the clip."}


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
    actions: list[str] = []


def plan_steps(spans: list[StepSpan], words: list[Word], mentions: list[Mention], events: list[Event],
               items: list[Item], duration: float, last_frame: float) -> list[StepPlan]:
    """Cuts the video into steps. Items go where they happened, not where they were mentioned."""
    plans: list[StepPlan] = []
    if spans:
        for s in spans:
            plans.append(StepPlan(id="", start=min(words[s.first_word].start, duration), end=min(words[s.last_word].end, duration),
                                  reference_frame=None,
                                  spoken=" ".join(w.text for w in words[s.first_word:s.last_word + 1])))
    else:
        for e in sorted(events, key=lambda e: (e.start, e.id)):
            if not plans or e.start - plans[-1].end > STEP_BREAK_S:
                plans.append(StepPlan(id="", start=e.start, end=e.end, reference_frame=None))
            plans[-1].end = max(plans[-1].end, e.end)
    live, said = [i for i in items if i.included], {m.id: m for m in mentions}
    if not plans and live:
        plans.append(StepPlan(id="", start=min(i.start for i in live), end=max(i.end for i in live),
                              reference_frame=None))
    if not plans:
        return []

    def home(t: float) -> StepPlan:
        return next((p for p in reversed(plans) if p.start <= t), plans[0])

    for item in live:
        p = home(item.start)
        p.item_ids.append(item.id)
        p.start, p.end = min(p.start, item.start), max(p.end, item.end)
    for m in mentions:
        if m.kind == "doneness":
            home(m.start).doneness.append(m.quote)
        elif m.kind == "duration" and m.heard:
            p = home(m.start)
            if all(said[t].heard != m.heard for t in p.time_ids):  # she often says the same time twice
                p.time_ids.append(m.id)
    for e in events:
        if e.kind != "add":
            p = home(e.start)
            p.actions.append(e.kind)
            later = plans.index(p) + 1  # an action may run on, but not into the picture of the next step
            p.end = max(p.end, min(e.end, plans[later].start) if later < len(plans) else e.end)
    for n, p in enumerate(plans, 1):
        p.id = f"s{n}"
        changes = [e.end for e in events if e.kind == "state_change" and p.start <= e.start <= p.end]
        p.reference_frame = min(max(changes, default=p.end), p.end, last_frame)
    return plans


def audit(raw: RawRecipe, plans: list[StepPlan]) -> list[str]:
    problems = []
    if [s.id for s in raw.steps] != [p.id for p in plans]:
        return [f"return exactly these step ids in this order: {', '.join(p.id for p in plans)}"]
    for step, plan in zip(raw.steps, plans):
        for field in (step.text, step.look_for or ""):
            bare = SLOT.sub(" ", field)
            if has_number(bare) or "{" in bare or "}" in bare:
                problems.append(f"step {step.id}: write amounts and times only as {{item:..}} or {{time:..}}")
        used = SLOT.findall(step.text)
        items = [ref for kind, ref in used if kind == "item"]
        if sorted(items) != sorted(plan.item_ids):
            problems.append(f"step {step.id}: use each of these once and no other item: {plan.item_ids or 'none'}")
        if {ref for kind, ref in used if kind == "time"} - set(plan.time_ids):
            problems.append(f"step {step.id}: unknown time")
        if SLOT.search(step.look_for or ""):
            problems.append(f"step {step.id}: look_for cannot hold placeholders")
        if step.look_for and not plan.doneness:
            problems.append(f"step {step.id}: she gave no cue here, leave look_for empty")
        if not step.text.strip():
            problems.append(f"step {step.id}: text is empty")
    return problems


def plain_text(item_ids: list[str], actions: list[str] = (), time_ids: list[str] = ()) -> str:
    """A step built by code, for when the writer fails or a correction changes the step."""
    parts = [f"Add {{item:{i}}}." for i in item_ids] + [VERBS[a] for a in dict.fromkeys(actions) if a in VERBS]
    parts += [f"Cook for {{time:{t}}}." for t in time_ids]
    return " ".join(parts) or "Watch this step in the video."


def fallback(plans: list[StepPlan]) -> RawRecipe:
    return RawRecipe(steps=[{"id": p.id, "text": plain_text(p.item_ids, p.actions, p.time_ids),
                             "look_for": " ".join(d for d in p.doneness if not has_number(d)) or None}
                            for p in plans])


def written(raw: RawRecipe, plans: list[StepPlan]) -> list[WrittenStep]:
    return [WrittenStep(id=p.id, text=s.text.strip(), look_for=(s.look_for or "").strip() or None, start=p.start,
                        end=p.end, reference_frame=p.reference_frame) for s, p in zip(raw.steps, plans)]


def phrase(item: Item) -> str:
    q = item.quantity
    amount = f"{'about ' if q.source == 'seen' else ''}{show(kitchen(q))} " if q.source != "unknown" else ""
    return f"{amount}{item.name}{' (optional)' if item.polarity == 'optional' else ''}"


def problems(tl: Timeline) -> list[str]:
    """The promises from the plan, checked on a finished timeline."""
    out = []
    base = tl.base_items if tl.log else tl.items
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
        if has_number(SLOT.sub(" ", f"{s.text} {s.look_for or ''}")):
            out.append(f"{s.id}: text holds a number")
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
    left = problems(tl)
    if left:
        raise ValueError("timeline failed its checks: " + "; ".join(left))
    return tl
