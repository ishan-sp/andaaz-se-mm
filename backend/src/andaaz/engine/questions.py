"""Decides what is worth asking. Ranked by how much the answer changes the recipe."""
from ..contracts import Quantity
from .numbers import kitchen, show
from .reconcile import canonical
from .contracts import AskDadi, Event, Item, Laid

MAX_QUESTIONS = 7


def build(items: list[Item], events: list[Event], laid: list[Laid] = ()) -> list[AskDadi]:
    """Pure: asking again after a correction gives the questions that are still open."""
    when = {e.id: e for e in events}
    used = {canonical(i.name) for i in items if i.included}
    waiting = [x.name for x in laid if x.name not in used][:4]  # stood ready, never seen going in
    ranked: list[tuple[float, float, AskDadi]] = []

    def ask(item: Item, kind: str, weight: float, prompt: str, **extra):
        ranked.append((-weight, item.start, AskDadi(
            id=f"q-{item.id}-{kind}", kind=kind, item_id=item.id, prompt=prompt, start=item.start, end=item.end,
            **extra)))

    for item in items:
        if item.rejected:
            continue
        if not item.name:
            if item.event_ids or item.mention_ids:
                much = f"{show(kitchen(item.quantity))} of something" if item.quantity.source != "unknown" else ""
                ask(item, "what_was_this", 3.0, f"She adds {much} here, but its name can't be heard. What is it?" if much
                    else "What did she add here?", options=waiting)
            continue
        if item.polarity == "not_added" or item.advised:
            continue
        unsure = item.group == "silent" and item.confidence < 0.75
        if not item.certain and (unsure or item.conflict == "She also said not to add this."):
            ask(item, "was_it_added", 2.5, f"Did she add {item.name} here?", options=["Yes", "No"])
        if item.ambiguous_with and not item.certain:
            options = [e for e in [*item.event_ids, *item.ambiguous_with] if e in when]
            ask(item, "which_one", 1.5, f"Which moment is the {item.name}?", options=options)
        if item.included and item.doubt and not item.certain and item.quantity.source in ("heard", "seen"):
            amount = show(kitchen(item.quantity))
            if item.doubt == "unclear":
                prompt = f"The recording is unclear here. Did she say {amount} of {item.name}?"
            else:
                usual = show(Quantity(source="heard", low=item.typical.low, high=item.typical.high, unit=item.typical.unit))
                prompt = f"{amount} of {item.name} is a lot. This dish usually takes {usual}. Is {amount} right?"
            ask(item, "which_amount", 2.4, prompt, amounts=[item.quantity])
        if not item.included or item.quantity.source != "unknown":
            continue
        said = next((i for i in items if i.included and i.name == item.name and i.start < item.start
                     and i.quantity.source == "heard"), None)
        if item.heard_options:
            ask(item, "which_amount", 2.2, f"She said more than one amount of {item.name}. Which is right?",
                amounts=item.heard_options)
        elif item.group == "silent" and said and not item.separate:
            ask(item, "same_or_more", 2.1,
                f"More {item.name} goes in here. Is it part of the {show(said.quantity)} she said, or extra?",
                options=["part", "extra"], other_id=said.id)
        else:
            ask(item, "amount", 2.0, f"How much {item.name} did she add here?", suggestion=item.suggestion)
    ranked.sort(key=lambda row: (row[0], row[1], row[2].id))
    return [q for _, _, q in ranked[:MAX_QUESTIONS]]
