"""Edits as a replayable log: undo, redo and any earlier version come for free."""
import re
import unicodedata
from decimal import Decimal
from statistics import median

from ..contracts import Quantity
from . import questions
from .contracts import Correction, Event, Item, Timeline


class CorrectionError(ValueError):
    """The edit does not fit this timeline."""


def _find(items: list[Item], item_id: str | None) -> Item:
    item = next((i for i in items if i.id == item_id), None)
    if item is None:
        raise CorrectionError("No such item.")
    return item


def _span(c: Correction, tl: Timeline) -> tuple[float, float]:
    if c.start is None or c.end is None or not c.start <= c.end <= tl.duration:
        raise CorrectionError("Choose a start and end inside the video.")
    return c.start, c.end


def move_to(items: list[Item], item: Item, event: Event) -> None:
    """Points an item at another event. If someone else holds it they trade, so no event is lost or used twice."""
    holder = next((i for i in items if event.id in i.event_ids and i is not item), None)
    if holder:
        holder.event_ids, item.event_ids = item.event_ids, holder.event_ids
        holder.start, holder.end, item.start, item.end = item.start, item.end, holder.start, holder.end
    else:
        item.start, item.end = event.start, event.end
    item.ambiguous_with = []
    for i in (item, holder):
        if i and i.quantity.source == "seen":  # measured at the wrong moment
            i.quantity, i.evidence_frames, i.scale_reference = Quantity(source="unknown"), [], None


def _edit(items: list[Item], c: Correction, tl: Timeline, n: int) -> None:
    if c.op == "add":
        if not c.name or not c.name.strip():
            raise CorrectionError("Give the ingredient a name.")
        start, end = _span(c, tl)
        items.append(Item(id=f"u{n}", group="silent", name=c.name.strip(), start=start, end=end, certain=True))
        return
    item = _find(items, c.item_id)
    if c.op == "set_amount":
        if c.low is None or c.high is None or not c.unit or c.low > c.high:
            raise CorrectionError("Give a low amount, a high amount and a unit.")
        item.quantity = Quantity(source="confirmed", low=c.low, high=c.high, unit=c.unit)
        item.certain, item.typical, item.suggestion = True, None, None
    elif c.op == "confirm":
        item.certain, item.rejected, item.conflict, item.polarity = True, False, None, "added"
        item.ambiguous_with = []
    elif c.op == "reject":
        item.rejected, item.certain = True, False
    elif c.op == "rename":
        if not c.name or not c.name.strip():
            raise CorrectionError("Give the ingredient a name.")
        item.name, item.certain = c.name.strip(), True
    elif c.op == "retime":
        item.start, item.end = _span(c, tl)
        item.ambiguous_with = []
    elif c.op == "choose_event":
        event = next((e for e in tl.events if e.id == c.other_id), None)
        if event is None or event.id not in [*item.ambiguous_with, *item.event_ids]:
            raise CorrectionError("That moment is not one of the choices.")
        move_to(items, item, event)
        item.certain = True
    elif c.op == "merge":
        other = _find(items, c.other_id)
        if other is item:
            raise CorrectionError("Choose two different items.")
        if item.quantity.source == "unknown":
            for field in ("quantity", "evidence_frames", "scale_reference"):
                setattr(item, field, getattr(other, field))
        item.mention_ids += other.mention_ids
        item.event_ids += other.event_ids
        item.start, item.end = min(item.start, other.start), max(item.end, other.end)
        item.name = item.name or other.name
        items.remove(other)


def _replay(tl: Timeline, log: list[Correction], revision: int) -> Timeline:
    base = tl.base_items if tl.log else tl.items
    items = [i.model_copy(deep=True) for i in base]
    for n, c in enumerate(log[:revision], 1):
        _edit(items, c, tl, n)
    return tl.model_copy(deep=True, update={
        "items": items, "base_items": [i.model_copy(deep=True) for i in base], "log": log, "revision": revision,
        "questions": questions.build(items, tl.events)})


def apply(tl: Timeline, c: Correction) -> Timeline:
    """A new edit after an undo replaces the undone ones, as in any editor."""
    return _replay(tl, [*tl.log[:tl.revision], c], tl.revision + 1)


def as_of(tl: Timeline, revision: int) -> Timeline:
    if not 0 <= revision <= len(tl.log):
        raise CorrectionError("No such version.")
    return _replay(tl, tl.log, revision)


def undo(tl: Timeline) -> Timeline:
    return as_of(tl, max(tl.revision - 1, 0))


def redo(tl: Timeline) -> Timeline:
    return as_of(tl, min(tl.revision + 1, len(tl.log)))


# --- what her "thoda sa" usually means -------------------------------------------

def habit_key(quote: str, name: str) -> str:
    def slug(text):
        text = unicodedata.normalize("NFC", text.lower())
        return re.sub(r"[^\w\u0900-\u0d7f]+", "-", text).strip("-")[:60]
    return f"CAL#{slug(quote)}#{slug(name)}"


def learn(table, sub: str, quote: str, name: str, q: Quantity) -> None:
    """Records one confirmed answer. Called by the answers route."""
    if q.source != "confirmed" or not quote or not name:
        raise CorrectionError("Only confirmed amounts are remembered.")
    table.update_item(
        Key={"PK": f"USER#{sub}", "SK": habit_key(quote, name)},
        UpdateExpression="SET samples = list_append(if_not_exists(samples, :none), :one)",
        ExpressionAttributeValues={":none": [], ":one": [
            {"low": Decimal(str(q.low)), "high": Decimal(str(q.high)), "unit": q.unit}]})


def usual(samples: list[dict]) -> Quantity | None:
    """Two or more answers in one unit make a suggestion. It never becomes the answer by itself."""
    recent = samples[-20:]
    if not recent:
        return None
    same = [s for s in recent if s["unit"] == recent[-1]["unit"]]
    if len(same) < 2:
        return None
    return Quantity(source="confirmed", low=float(median(s["low"] for s in same)),
                    high=float(median(s["high"] for s in same)), unit=same[-1]["unit"])
