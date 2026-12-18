"""Read-only questions about a timeline. No AWS, no models: every answer is a lookup."""
from functools import cache
from typing import Literal

from ..contracts import Ingredient, Question, Recipe, Step
from .audit import SLOT, phrase, plain_text
from .contracts import Cut, EditList, Event, Evidence, Gap, Item, Moment, Timeline
from .numbers import show
from .reconcile import canonical

Preset = Literal["full", "compact", "ingredients", "doneness"]
SNAP_S = 0.4
WHY = {"matched": "She said it and the video shows it.", "silent": "The video shows it. She did not mention it.",
       "unseen": "She said it. It was not visible in the video."}


class TimelineView:
    def __init__(self, tl: Timeline):
        self.tl = tl
        self.items = {i.id: i for i in tl.items}
        self.events = {e.id: e for e in tl.events}
        self.mentions = {m.id: m for m in tl.mentions}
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

    def edit_list(self, preset: Preset | str = "compact") -> EditList:
        """Which parts to play, as data. `step:s2` gives one step."""
        live = [i for i in self.tl.items if i.included]
        if preset == "full":
            cuts = [Cut(start=0, end=self.tl.duration)]
        elif preset == "ingredients":
            cuts = [self.clip(i.id) for i in live]
        elif preset == "doneness":
            cuts = [self.cut(m.start, m.end, m.quote, 1.0) for m in self.tl.mentions if m.kind == "doneness"]
            cuts += [self.clip(e.id) for e in self.tl.events if e.kind == "state_change"]
        elif preset == "compact":
            cuts = [self.clip(i.id) for i in live]
            cuts += [self.cut(m.start, m.end, m.quote, 1.0) for m in self.tl.mentions if m.kind == "doneness"]
            for s in self.tl.steps:  # every step stays in, even one with nothing added
                if not any(c.start < s.end and c.end > s.start for c in cuts):
                    cuts.append(self.cut(s.start, min(s.end, s.start + 4), self.steps()[s.id].instruction))
        elif preset.startswith("step:"):
            cuts = [self.clip(preset[5:])]
        else:
            raise KeyError(preset)
        joined: list[Cut] = []
        for c in sorted(cuts, key=lambda c: (c.start, c.end)):
            if c.end <= c.start:
                continue
            if joined and c.start <= joined[-1].end:
                last = joined[-1]
                last.end = max(last.end, c.end)
                if c.caption and c.caption not in last.caption:
                    last.caption = f"{last.caption} · {c.caption}" if last.caption else c.caption
            else:
                joined.append(c.model_copy())
        return EditList(preset=preset, cuts=joined, seconds=round(sum(c.end - c.start for c in joined), 3))

    # --- writing it down -------------------------------------------------------------

    def text(self, template: str) -> str:
        """Fills the placeholders. This is the only place an amount enters the text."""
        def fill(match):
            kind, ref = match.groups()
            if kind == "item":
                return phrase(self.items[ref])
            return show(self.mentions[ref].heard)
        return SLOT.sub(fill, template)

    def _step_text(self, step, extra: list[str]) -> str:
        refs = [ref for kind, ref in SLOT.findall(step.text) if kind == "item"]
        keep = [r for r in refs if r in self.items and self.items[r].included]
        if keep != refs:  # a correction removed something, so the old sentence no longer holds
            times = [ref for kind, ref in SLOT.findall(step.text) if kind == "time"]
            return self.text(plain_text(keep + extra, time_ids=times))
        more = f" {plain_text(extra)}" if extra else ""
        return self.text(step.text + more)

    def _steps(self) -> dict[str, Step]:
        """Steps as they read now, with every correction applied."""
        written = {ref for s in self.tl.steps for kind, ref in SLOT.findall(s.text) if kind == "item"}
        extra: dict[str, list[str]] = {}
        for i in self._live():
            if i.id not in written and self.tl.steps:
                home = next((s for s in reversed(self.tl.steps) if s.start <= i.start), self.tl.steps[0])
                extra.setdefault(home.id, []).append(i.id)
        out = {}
        for s in self.tl.steps:
            more = extra.get(s.id, [])
            refs = [ref for kind, ref in SLOT.findall(s.text) if kind == "item" and ref in self.items]
            out[s.id] = Step(id=s.id, instruction=self._step_text(s, more), look_for=s.look_for, start=s.start,
                             end=s.end, reference_frame=s.reference_frame,
                             cue_ids=[r for r in refs if self.items[r].included] + more)
        return out

    def _live(self) -> list[Item]:
        return sorted((i for i in self.tl.items if i.included), key=lambda i: (i.start, i.id))

    def recipe(self) -> Recipe:
        """Today's recipe contract, so every screen built on it keeps working."""
        return Recipe(
            title=self.tl.title, steps=list(self.steps().values()),
            ingredients=[Ingredient(
                name=i.name + (" (optional)" if i.polarity == "optional" else ""), quantity=i.quantity, cue_id=i.id,
                typical=show(i.typical) if i.typical and i.quantity.source == "unknown" else None)
                for i in self._live()],
            # The current screens only know how to ask for an amount. The rest stay on the timeline.
            questions=[Question(id=q.id, cue_id=q.item_id, prompt=q.prompt, start=q.start, end=q.end)
                       for q in self.tl.questions if q.kind == "amount"])
