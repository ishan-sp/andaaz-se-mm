"""Read-only questions about a timeline. No AWS, no models: every answer is a lookup."""
from functools import cache
from typing import Literal

from ..contracts import Ingredient, Question, Recipe, Step
from .audit import SLOT, phrase, plain_text
from .contracts import Cut, EditList, Event, Evidence, Gap, Item, Moment, Timeline
from .numbers import kitchen, show
from .reconcile import REPEAT_S, canonical

Preset = Literal["full", "compact", "ingredients", "doneness"]
SNAP_S = 0.4
FILM_S = 90.0  # the short film is never longer than this, or half the video
LONG_POUR_S = 6.0
WHY = {"matched": "She said it and the video shows it.", "silent": "The video shows it. She did not mention it.",
       "unseen": "She said it. It was not visible in the video."}


def _join(cuts: list[Cut]) -> list[Cut]:
    """In time order, with anything that touches joined."""
    out: list[Cut] = []
    for c in sorted(cuts, key=lambda c: (c.start, c.end)):
        if c.end <= c.start:
            continue
        if out and c.start <= out[-1].end:
            last = out[-1]
            last.end = max(last.end, c.end)
            last.item_ids = list(dict.fromkeys([*last.item_ids, *c.item_ids]))
            if c.caption and c.caption not in last.caption:
                last.caption = f"{last.caption} · {c.caption}" if last.caption else c.caption
        else:
            out.append(c.model_copy(deep=True))
    return out


def _length(cuts: list[Cut]) -> float:
    return sum(c.end - c.start for c in cuts)


class TimelineView:
    def __init__(self, tl: Timeline):
        self.tl = tl
        self.items = {i.id: i for i in tl.items}
        self.events = {e.id: e for e in tl.events}
        self.mentions = {m.id: m for m in tl.mentions}
        self._templates = cache(self._write)
        self.steps = cache(self._steps)  # a view never changes, so write the steps once

    # --- moving through the video -----------------------------------------------

    def _clamp(self, t: float) -> float:
        return min(max(t, 0.0), self.tl.duration)

    def state_at(self, t: float) -> list[Item]:
        """Everything in the pan by time t."""
        return sorted((i for i in self.tl.items if i.included and i.start <= t), key=lambda i: (i.start, i.id))

    def at(self, t: float) -> Moment:
        t = self._clamp(t)
        step = next((s for s in reversed(self.tl.steps) if s.start <= t <= s.end), None)
        return Moment(t=t, step_id=step.id if step else None,
                      words=" ".join(w.text for w in self.tl.words if w.start <= t + 1.5 and w.end >= t - 1.5),
                      event_ids=[e.id for e in self.tl.events if e.start <= t <= e.end],
                      item_ids=[i.id for i in self.state_at(t)])

    def next(self, t: float, kind: str | None = None) -> Event | None:
        later = [e for e in self.tl.events if e.start > t and kind in (None, e.kind)]
        return min(later, key=lambda e: (e.start, e.id), default=None)

    def previous(self, t: float, kind: str | None = None) -> Event | None:
        earlier = [e for e in self.tl.events if e.end < t and kind in (None, e.kind)]
        return max(earlier, key=lambda e: (e.end, e.id), default=None)

    def between(self, start: float, end: float) -> list[Event]:
        return sorted((e for e in self.tl.events if e.start <= end and e.end >= start), key=lambda e: (e.start, e.id))

    def find(self, ingredient: str) -> list[Item]:
        """Skip to ghee: every time it went in, in order. Understands doodh as well as milk."""
        wanted = canonical(ingredient)
        hits = [i for i in self.tl.items if i.included and wanted and (
            canonical(i.name) == wanted or wanted in (canonical(i.name) or "").split())]
        return sorted(hits, key=lambda i: (i.start, i.id))

    def gaps(self) -> list[Gap]:
        return sorted(self.tl.coverage.gaps, key=lambda g: g.start)

    # --- why we believe it --------------------------------------------------------

    def evidence(self, item_id: str) -> Evidence:
        item = self.items[item_id]
        frames = item.evidence_frames or sorted({f for e in item.event_ids for f in self.events[e].frames})
        return Evidence(item_id=item.id, group=item.group, frames=frames, why=self.explain(item_id),
                        quotes=[self.mentions[m].quote for m in item.mention_ids], clip=self.clip(item_id))

    def explain(self, item_id: str) -> str:
        item = self.items[item_id]
        if item.id.startswith("u"):
            return "A person added this."
        parts = [WHY[item.group]]
        source = item.quantity.source
        if source == "heard":
            parts.append("The amount is in her words.")
        elif source == "seen":
            parts.append(f"The amount is estimated from the video, judged against the {item.scale_reference}.")
            if kitchen(item.quantity) != item.quantity:
                parts.append(f"The exact estimate is {show(item.quantity)}.")
        elif source == "confirmed":
            parts.append("A person confirmed the amount.")
        else:
            parts.append("The amount is not known yet.")
        if item.conflict:
            parts.append(item.conflict)
        return " ".join(parts)

    # --- cutting video -------------------------------------------------------------

    def _edge(self, t: float, *, opening: bool) -> float:
        """Moves a cut off any word, then to the middle of a nearby silence."""
        for low, high in self.tl.silences:
            middle = (low + high) / 2
            if abs(middle - t) <= SNAP_S and not any(w.start < middle < w.end for w in self.tl.words):
                if (middle <= t) == opening or middle == t:
                    return self._clamp(middle)
        moved = True
        while moved:
            moved = False
            for w in self.tl.words:
                if w.start < t < w.end:
                    t, moved = (w.start if opening else w.end), True
        return self._clamp(t)

    def cut(self, start: float, end: float, caption: str = "", pad: float = 0.0) -> Cut:
        a = self._edge(self._clamp(start - pad), opening=True)
        b = self._edge(self._clamp(end + pad), opening=False)
        return Cut(start=a, end=max(a, b), caption=caption)

    def clip(self, any_id: str, pad: float = 1.0) -> Cut:
        """A clip for any item, event, mention or step."""
        step = next((s for s in self.tl.steps if s.id == any_id), None)
        thing = self.items.get(any_id) or self.events.get(any_id) or self.mentions.get(any_id) or step
        if thing is None:
            raise KeyError(any_id)
        caption = self.steps()[step.id].instruction if step else phrase(thing) if isinstance(thing, Item) and thing.name else ""
        return self.cut(thing.start, thing.end, caption, pad)

    def moments(self, item: Item) -> list[tuple[float, float]]:
        """When this goes in. Tipping a bowl three times is one moment, unless something else went in between."""
        if item.placed or not item.event_ids:
            return [(item.start, item.end)]
        spans = sorted((self.events[e].start, self.events[e].end) for e in item.event_ids)
        # Glimpses before the real one, such as pointing at the bowl, are not part of it.
        out: list[tuple[float, float]] = []
        for a, b in (s for s in spans if s[1] >= item.start):
            apart = not out or a - out[-1][1] > REPEAT_S or any(
                o is not item and o.included and o.event_ids and out[-1][1] < o.start < a for o in self.tl.items)
            if apart:
                out.append((a, b))
            else:
                out[-1] = out[-1][0], max(out[-1][1], b)
        return out or [(item.start, item.end)]

    def _pieces(self) -> list[tuple[int, Cut]]:
        """Candidates for the short film. Low numbers matter most."""
        out: list[tuple[int, Cut]] = []
        steps = self.steps()
        for item in self._live():
            for n, (a, b) in enumerate(self.moments(item)):
                long = b - a > LONG_POUR_S
                first = self.cut(a - 0.5, a + 3.5 if long else b + 0.5, phrase(item))
                first.item_ids = [item.id]
                out.append((0 if n == 0 else 3, first))
                if long:  # keep the start and the end of a long pour
                    last = self.cut(b - 2, b + 0.3, phrase(item))
                    last.item_ids = [item.id]
                    out.append((4, last))
        for m in self.tl.mentions:
            if m.kind == "doneness":
                cue = next((s.look_for for s in steps.values() if s.look_for and s.start <= m.start <= s.end), None)
                out.append((1, self.cut(m.start - 0.3, m.end + 0.3, cue or m.quote)))
        # Turning the gas on, up or down is part of the method, so the film never skips it.
        for m in self.tl.mentions:
            if m.kind == "heat" and m.tense == "now" and m.polarity == "added":
                out.append((1, self.cut(m.start - 0.3, m.end + 0.8, (m.gloss or m.quote).capitalize())))
        for e in self.tl.events:
            if e.kind == "heat":
                out.append((1, self.cut(e.start - 0.3, min(e.end, e.start + 3) + 0.3)))
        for s in self.tl.steps:
            done = [e for e in self.tl.events if e.kind == "state_change" and s.start <= e.start <= s.end]
            if done:
                out.append((2, self.cut(max(done[-1].start, done[-1].end - 3), done[-1].end, steps[s.id].look_for or "")))
            elif not any(c.start < s.end and c.end > s.start for _, c in out):  # nothing else shows this step
                out.append((2, self.cut(s.start, min(s.end, s.start + 4), steps[s.id].instruction)))
        return out

    def edit_list(self, preset: Preset | str = "compact") -> EditList:
        """Which parts to play, as data. `step:s2` gives one step."""
        left_out = 0
        if preset == "full":
            cuts = [Cut(start=0, end=self.tl.duration)]
        elif preset == "ingredients":
            cuts = [self.cut(a, b, phrase(i), 0.5).model_copy(update={"item_ids": [i.id]})
                    for i in self._live() for a, b in self.moments(i)]
        elif preset == "doneness":
            cuts = [self.cut(m.start, m.end, m.quote, 1.0) for m in self.tl.mentions if m.kind == "doneness"]
            cuts += [self.clip(e.id) for e in self.tl.events if e.kind == "state_change"]
        elif preset == "compact":
            cuts, limit = [], min(FILM_S, self.tl.duration / 2)
            for _, piece in sorted(self._pieces(), key=lambda row: (row[0], row[1].start)):
                if not cuts or _length(_join([*cuts, piece])) <= limit:
                    cuts.append(piece)
            shown = {i for c in cuts for i in c.item_ids}
            left_out = sum(i.id not in shown for i in self._live())
        elif preset.startswith("step:"):
            cuts = [self.clip(preset[5:])]
        else:
            raise KeyError(preset)
        cuts = _join(cuts)
        return EditList(preset=preset, cuts=cuts, seconds=round(_length(cuts), 3), left_out=left_out)

    # --- writing it down -------------------------------------------------------------

    def text(self, template: str) -> str:
        """Fills the placeholders. This is the only place an amount enters the text."""
        def fill(match):
            kind, ref = match.groups()
            if kind == "item":
                return phrase(self.items[ref])
            return show(self.mentions[ref].heard)
        return SLOT.sub(fill, template)

    @property
    def templates(self) -> dict[str, tuple[str, list[str]]]:
        """Each step's text with its slots, as it reads after corrections, and the additions it uses."""
        return self._templates()

    def _write(self) -> dict[str, tuple[str, list[str]]]:
        refs = {s.id: [ref for kind, ref in SLOT.findall(s.text) if kind == "item"] for s in self.tl.steps}
        written = {r for rows in refs.values() for r in rows}
        extra: dict[str, list[str]] = {}
        for i in self._live():
            if i.id not in written and self.tl.steps:
                home = next((s for s in reversed(self.tl.steps) if s.start <= i.start), self.tl.steps[0])
                extra.setdefault(home.id, []).append(i.id)
        out = {}
        for s in self.tl.steps:
            more = extra.get(s.id, [])
            keep = [r for r in refs[s.id] if r in self.items and self.items[r].included]
            if keep != refs[s.id]:  # a correction removed something, so the old sentence no longer holds
                times = [ref for kind, ref in SLOT.findall(s.text) if kind == "time"]
                text = plain_text(keep + more, time_ids=times)
            else:
                text = s.text + (f" {plain_text(more)}" if more else "")
            out[s.id] = text, keep + more
        return out

    def _steps(self) -> dict[str, Step]:
        """Steps as they read now, with every correction applied."""
        return {s.id: Step(id=s.id, instruction=self.text(self.templates[s.id][0]), look_for=s.look_for, start=s.start,
                           end=s.end, reference_frame=s.reference_frame, cue_ids=self.templates[s.id][1])
                for s in self.tl.steps}

    def _live(self) -> list[Item]:
        return sorted((i for i in self.tl.items if i.included), key=lambda i: (i.start, i.id))

    def recipe(self) -> Recipe:
        """Today's recipe contract, so every screen built on it keeps working."""
        return Recipe(
            title=self.tl.title, steps=list(self.steps().values()),
            ingredients=[Ingredient(
                name=i.name + (" (optional)" if i.polarity == "optional" else ""), quantity=kitchen(i.quantity), cue_id=i.id,
                typical=show(i.typical) if i.typical and i.quantity.source == "unknown" else None)
                for i in self._live()],
            # The current screens only know how to ask for an amount. The rest stay on the timeline.
            questions=[Question(id=q.id, cue_id=q.item_id, prompt=q.prompt, start=q.start, end=q.end)
                       for q in self.tl.questions if q.kind in ("amount", "which_amount")])
