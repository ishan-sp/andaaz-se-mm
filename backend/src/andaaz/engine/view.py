"""Read-only questions about a timeline. No AWS, no models: every answer is a lookup."""
from functools import cache
from typing import Literal

from ..contracts import Ingredient, Question, Recipe, Step
from .align import ENDS, whole
from .audit import SLOT, phrase, plain_text, without
from .contracts import Cut, EditList, Event, Evidence, Gap, Item, Moment, Timeline
from .numbers import kitchen, show
from .reconcile import REPEAT_S, canonical

Preset = Literal["full", "compact", "ingredients", "doneness"]
SNAP_S = 0.4
FILM_S = 120.0  # the short film is never longer than this, or about half the video
WHOLE_S = 24.0  # a step this short is shown from start to end: nothing to skip, nothing to cut
SHOT_S = 16.0  # one shot: a whole sentence and the pour it belongs to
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


def _follow(cuts: list[Cut]) -> list[Cut]:
    """In time order, each starting no earlier than the last one ended. A gap too short to notice is played, not jumped."""
    out: list[Cut] = []
    for c in sorted(cuts, key=lambda c: (c.start, c.end)):
        if out:
            if c.end <= out[-1].end:
                continue
            c = c.model_copy(update={"start": max(c.start, out[-1].end)})
            if c.start - out[-1].end < 1.2 and c.caption == out[-1].caption:
                out[-1].end = c.end
                out[-1].item_ids = [*out[-1].item_ids, *c.item_ids]
                continue
            if c.start - out[-1].end < 1.2:
                out[-1].end = c.start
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
        if item.advised:
            return "She forgot this on camera, and says to add it."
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

    def _shots(self) -> list[tuple[int, str, Cut]]:
        """What the short film could show, in order: for each step its one sentence that matters, with the pour it is about,
        then any other pour. Low numbers matter most. Nobody is cut off mid-sentence, and no second is shown twice."""
        out: list[tuple[int, str, Cut]] = []
        words = self.tl.words
        steps, live = sorted(self.tl.steps, key=lambda s: (s.start, s.end)), self._live()
        for n, s in enumerate(steps):
            low, high = s.start, min(s.end, steps[n + 1].start) if n + 1 < len(steps) else s.end
            pours = [(a, b, i.id) for i in live for a, b in self.moments(i) if low <= (a + b) / 2 < high]  # or where she names it
            # Tipping a mixture into the pan is worth seeing too, though nothing new goes in.
            pours += [(e.start, e.end, "") for e in self.tl.events if e.kind == "transfer" and low <= (e.start + e.end) / 2 < high]
            first = min(pours, default=None)
            a, b = s.film or ((first[0] - 1, first[1] + 1) if first else (low, min(high, low + 6)))
            shots, ids = [], []
            for p, q, ref in sorted(pours):
                if max(b, q + 0.7) - min(a, p - 0.5) <= SHOT_S:
                    a, b = min(a, p - 0.5), max(b, q + 0.7)
                    ids += [ref] if ref else []
                else:
                    shots.append((2, p - 0.7, min(q, p + 6) + 0.9, [ref] if ref else []))
            # Lighting the gas and waiting are part of the method, so they count as much as a pour.
            shots.append((0 if ids or s.heat or s.film else 1, a, b, ids))
            for rank, a, b, ids in shots:
                a, b = max(a, low), min(b, high)
                spoken = [k for k, w in enumerate(words) if w.end > a + 0.2 and w.start < b - 0.2]
                if spoken:
                    c, d = whole(words, (spoken[0], spoken[-1]), low, high)
                    a, b = min(a, c), max(b, d)
                    for w in words:  # widening for a pour may have landed inside a word
                        a, b = w.start if w.start < a < w.end else a, w.end if w.start < b < w.end else b
                a, b = max(a, low), min(b, high)
                a = self._clean_start(a, min((p for p, *_ in pours if p >= a), default=b))
                if b - a >= 1:
                    out.append((rank, s.id, Cut(start=a, end=b, caption=s.title or f"Step {n + 1}", item_ids=ids)))
        return out

    def _off_words(self, cuts: list[Cut]) -> list[Cut]:
        """The last word on cutting: no word is ever heard in part, whatever happened before."""
        out, last = [], 0.0
        for c in _follow(cuts):
            a, b = max(c.start, last), c.end
            for w in self.tl.words:
                if w.start < a < w.end:
                    a = w.start if w.start >= last else w.end
                if w.start < b < w.end:
                    b = w.end
            if b > a:
                out.append(c.model_copy(update={"start": a, "end": b}))
                last = b
        return out

    def _clean_start(self, a: float, pour: float) -> float:
        """A shot widened for a pour can open on the last word or two of another sentence. Starts after them, if the pour is
        still seen going in."""
        inside = [k for k, w in enumerate(self.tl.words) if w.end > a + 0.05]
        if not inside or not inside[0] or self.tl.words[inside[0] - 1].text.endswith(ENDS):
            return a
        for w in self.tl.words[inside[0]:inside[0] + 3]:
            if w.text.endswith(ENDS) and w.end <= pour + 0.8:
                return max(a, w.end)
        return a

    def _film(self, limit: float) -> list[Cut]:
        """Every step gets its moment first, in a short form if need be. What time is left goes to the fuller versions, the
        ones that matter most first, so a long recipe never loses its ending."""
        rows, best = self._shots(), {}
        for rank, step, shot in rows:
            if step not in best or (-len(shot.item_ids), rank) < (-len(best[step][1].item_ids), best[step][0]):
                best[step] = rank, shot
        share = max(5.0, limit / max(len(best), 1))
        chosen = {step: self._short(step, shot, share) for step, (_, shot) in best.items()}
        while len(chosen) > 1 and _length(list(chosen.values())) > limit:  # more steps than time: the plainest go
            chosen.pop(max(chosen, key=lambda s: (best[s][0], chosen[s].end - chosen[s].start)))
        spare = limit - _length(list(chosen.values()))
        for step, (_, shot) in sorted(best.items(), key=lambda row: row[1][0]):
            more = (shot.end - shot.start) - (chosen[step].end - chosen[step].start) if step in chosen else spare + 1
            if 0 < more <= spare:
                chosen[step], spare = shot, spare - more
        cuts = list(chosen.values())
        for _, step, shot in sorted(rows, key=lambda row: (row[0], row[2].start)):
            if step in chosen and shot is not best[step][1] and shot.end - shot.start <= spare:
                cuts.append(shot)
                spare -= shot.end - shot.start
        return self._off_words(cuts)

    def _short(self, step: str, shot: Cut, share: float) -> Cut:
        """The part of a shot that fits its share: from the start of a sentence to the end of one, or else just the pour."""
        if shot.end - shot.start <= share:
            return shot
        words = [(k, w) for k, w in enumerate(self.tl.words) if w.start >= shot.start - 0.05 and w.end <= shot.end + 0.05]
        starts = [shot.start] + [w.start for k, w in words if k and self.tl.words[k - 1].text.endswith(ENDS)]
        stops = [shot.end] + [w.end for _, w in words if w.text.endswith(ENDS)]
        pours = [self.items[i] for i in shot.item_ids if i in self.items]
        fits = [(sum(a <= p.start <= b for p in pours), b - a, a, b) for a in starts for b in stops if 3 <= b - a <= share]
        if fits:
            _, _, a, b = max(fits)
        else:
            a = max(shot.start, pours[0].start - 0.5) if pours else shot.start
            a, b = self._edge(a, opening=True), self._edge(min(a + share, shot.end), opening=False)
        return shot.model_copy(update={"start": max(a, shot.start), "end": min(b, shot.end)})

    def shots(self) -> dict[str, list[Cut]]:
        """What each step shows on its own."""
        out: dict[str, list[Cut]] = {}
        for _, step, cut in self._shots():
            out.setdefault(step, []).append(cut)
        steps = sorted(self.tl.steps, key=lambda s: (s.start, s.end))
        for s, after in zip(steps, [*steps[1:], None]):
            end = min(s.end, after.start) if after else s.end
            if 1 <= end - s.start <= WHOLE_S:
                out[s.id] = [Cut(start=s.start, end=end, caption=s.title or "", item_ids=[x for c in out.get(s.id, []) for x in c.item_ids])]
        return {step: self._off_words(cuts) for step, cuts in out.items()}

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
            cuts = self._film(min(FILM_S, self.tl.duration * 0.6))
            shown = {i for c in cuts for i in c.item_ids}
            left_out = sum(i.id not in shown for i in self._live())
        elif preset.startswith("step:"):
            cuts = [self.clip(preset[5:])]
        else:
            raise KeyError(preset)
        if preset != "compact":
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
                text = without(s.text, set(refs[s.id]) - set(keep))
            else:
                text = s.text
            out[s.id] = " ".join(t for t in (text, plain_text(more)) if t) or f"{s.title or 'Nothing more goes in here'}.", keep + more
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
