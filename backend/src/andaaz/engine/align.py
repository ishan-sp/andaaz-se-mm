"""Puts her words, the pictures and the steps on one clock. Plain code: same reading, same answer."""
import re
from bisect import bisect_left, bisect_right

from ..contracts import Quantity, Word
from .contracts import Doing, Event, Laid, Mention, Pour, RawDoing, RawFood, RawReading
from .numbers import TIME_UNITS, count, joined, has_number, is_number, parse_amount, unit_name
from .read import ENDS
from .reconcile import canonical

UNCLEAR = 0.5  # Transcribe's own doubt about a word. Units are often marked low and still right, so only numbers count.
NEAR_WORDS = 25  # an amount further than this from the food's name belongs to something else
LEAD_S, TAIL_S = 0.3, 0.4
SHOW_S = 16.0  # the longest a step needs to be shown for
FLAME = re.compile(r"\b(?:low|medium|high|slow|gentle|strong|full|flame|simmer|off)\b", re.I)  # "until hot" is a sign, not a flame


def _span(words: list[Word], first: int | None, last: int | None) -> tuple[int, int] | None:
    return (first, last) if first is not None and last is not None and 0 <= first <= last < len(words) else None


def _text(words: list[Word], span: tuple[int, int]) -> str:
    return " ".join(w.text for w in words[span[0]:span[1] + 1])


def amount(f: RawFood, words: list[Word], said: tuple[int, int] | None) -> tuple[str | None, Quantity | None, Quantity | None]:
    """(her words, what code reads in them, what the model reads when code can't)."""
    span = _span(words, f.amount_first, f.amount_last)
    unit = unit_name(f.unit)
    if span is None and said and f.low and unit:  # it read an amount but did not say where: look right around the name
        for a in range(said[0], max(said[0] - 5, -1), -1):
            near = parse_amount(_text(words, (a, said[1])), before=words[a - 1].text if a else "")
            if near and (near.low, near.high, near.unit) == (f.low, f.high or f.low, unit):
                f.amount_first, f.amount_last = a, said[1]
                return _text(words, (a, said[1])), near, None
    if span is None or span[1] - span[0] > 8 or said and min(abs(span[0] - said[1]), abs(said[0] - span[1])) > NEAR_WORDS:
        return None, None, None
    quote = _text(words, span)
    heard = parse_amount(quote, before=words[span[0] - 1].text if span[0] else "")
    if heard and heard.unit in TIME_UNITS:
        heard = None
    claimed = None
    if heard is None and f.low and f.low <= (f.high or f.low) and unit and unit not in TIME_UNITS:
        claimed = Quantity(source="heard", low=f.low, high=f.high or f.low, unit=unit)
    return quote, heard, claimed


def unnamed(f: RawFood, words: list[Word]) -> RawFood | None:
    """"A quarter spoon (name lost) and a little lemon juice": the amount is not the lemon's. Splits it off as a food
    without a name, so that it is looked for and asked about, and never given to the wrong food."""
    said, span = _span(words, f.said_first, f.said_last), _span(words, f.amount_first, f.amount_last)
    if not said or not span or span[1] >= said[0] or not joined(_text(words, (span[1] + 1, said[0]))) \
            or not parse_amount(_text(words, span)) or joined(_text(words, span)):
        return None
    lost = RawFood(amount_first=span[0], amount_last=span[1], low=f.low, high=f.high, unit=f.unit)
    f.amount_first = f.amount_last = f.low = f.high = f.unit = None
    return lost


def align(parts: list[RawReading], words: list[Word], pours: list[Pour], duration: float,
          last_frame: float) -> tuple[list[Doing], list[Mention], list[Event], list[Laid], list[str]]:
    """Turns the reading into mentions, events and steps that point at each other. Anything that points at words or
    moments that do not exist is dropped here."""
    mentions: list[Mention] = []
    events: list[Event] = []
    doings: list[Doing] = []
    scanned = {int(p.id[1:]): p for p in pours}

    def clip(t: float) -> float:
        return min(max(t, 0.0), duration)

    def mention(kind: str, span: tuple[int, int], **more) -> str:
        start = clip(words[span[0]].start)
        mentions.append(Mention(id=f"m{len(mentions) + 1}", kind=kind, first_word=span[0], last_word=span[1], start=start,
                                end=max(start, clip(words[span[1]].end)), quote=_text(words, span), **more))
        return mentions[-1].id

    def event(kind: str, a: float, b: float, name: str | None, **more) -> str:
        a, b = clip(a), clip(b)
        events.append(Event(id=f"e{len(events) + 1}", kind=kind, start=a, end=b, ingredient=name,
                            frames=sorted({min(round(t * 2) / 2, last_frame) for t in (a, (a + b) / 2, b)}), **more))
        return events[-1].id

    def food(f: RawFood, home: tuple[int, int] | None) -> tuple[str | None, str | None]:
        name = canonical(f.ingredient)
        if not name and f.amount_first is None:
            return None, None
        said, mid, eid = _span(words, f.said_first, f.said_last), None, None
        quote, heard, claimed = amount(f, words, said)
        if said is None and quote:
            said = f.amount_first, f.amount_last
        if said:
            whole = said
            if quote:
                whole = min(said[0], f.amount_first), max(said[1], f.amount_last)
            # The quote runs from the amount to the name, but a long detour between them is left out.
            span = whole if whole[1] - whole[0] <= 12 else said
            mid = mention("ingredient", span, ingredient=name, amount_quote=quote, heard=heard, claimed=claimed,
                          polarity="added" if f.use == "added" else "optional", advised=f.use == "advised",
                          takes_back=canonical(f.corrects), unclear=bool(heard) and any(
                              w.confidence < UNCLEAR and is_number(w.text) for w in words[f.amount_first:f.amount_last + 1]))
        if f.use != "advised":
            pour = scanned.get(f.pour)
            if pour:
                eid = event("add", pour.start, pour.end, name, pour=pour.id, look=pour.look, detectors=["reading", "scan"],
                            mention_id=mid, confidence=f.sure)
            elif f.lands_from is not None:
                a, b = sorted((f.lands_from, f.lands_to if f.lands_to is not None else f.lands_from))
                if 0 <= a <= duration:
                    eid = event("add", a, b, name, detectors=["reading"], mention_id=mid, confidence=f.sure)
        return mid, eid

    for s in (s for p in parts for s in p.steps):
        span = _span(words, s.first_word, s.last_word)
        times = []
        for t in s.times:
            at = _span(words, t.first_word, t.last_word)
            heard = parse_amount(_text(words, at)) if at and at[1] - at[0] <= 8 else None
            if heard and heard.unit in TIME_UNITS and all(heard != m.heard for m in mentions if m.id in times):
                times.append(mention("duration", at, heard=heard, amount_quote=_text(words, at)))
        for n in range(len(s.foods), 0, -1):
            if lost := unnamed(s.foods[n - 1], words):
                s.foods.insert(n - 1, lost)
                s.text = re.sub(r"\{(\d+)\}", lambda m: f"{{{int(m.group(1)) + (int(m.group(1)) >= n)}}}", s.text)
        refs = [food(f, span) for f in s.foods]
        claimed = {f.pour for f in s.foods}
        moves = [event("transfer", scanned[n].start, scanned[n].end, None, pour=scanned[n].id, look=scanned[n].look,
                       detectors=["scan"], confidence=scanned[n].sure) for n in dict.fromkeys(s.moves)
                 if n in scanned and n not in claimed]
        look = _span(words, s.look_first, s.look_last)
        if look and s.look_for:
            mention("doneness", look, gloss=s.look_for.strip()[:200])
        start, end = sorted((clip(s.start), clip(s.end)))
        doings.append(Doing(title=" ".join(s.title.split())[:60], text=" ".join(s.text.split()), start=start, end=end,
                            words=span, film=_span(words, s.film_first, s.film_last), show=_show(s, start, end), foods=refs, moves=moves, times=times,
                            look_for=(s.look_for or "").strip() or None, heat=s.heat.strip()[:60] if s.heat and FLAME.search(s.heat) else None,
                            prepared=[(canonical(f.ingredient), f.preparation) for f in s.foods if f.preparation and f.ingredient]))
    tools, laid = [], {}
    for p in parts:
        for t in p.tips:
            at = _span(words, t.first_word, t.last_word)
            if at and t.text.strip() and (not has_number(t.text) or has_number(_text(words, at))):
                mention("tip", at, gloss=" ".join(t.text.split())[:200])
        at = _span(words, p.serves.first_word, p.serves.last_word) if p.serves else None
        if at and count(_text(words, at)):
            mention("serves", at, gloss=f"serves {count(_text(words, at))}")
        tools += [t.strip().lower()[:40] for t in p.tools if t.strip()]
        for x in p.unused:
            if name := canonical(x.ingredient):
                laid.setdefault(name, Laid(name=name, frame=min(max(round(x.at * 2) / 2, 0.0), last_frame)))
    used = {m.ingredient for m in mentions} | {e.ingredient for e in events}
    doings.sort(key=lambda d: (d.start, d.end))
    advised = {m.id for m in mentions if m.advised}
    doings = fold(doings, advised)
    return doings, mentions, events, [x for n, x in laid.items() if n not in used], list(dict.fromkeys(tools))[:8]


def fold(doings: list[Doing], advised: set[str]) -> list[Doing]:
    """A step with nothing to watch, because the cook only says to add something or it is over in a moment, joins the
    step before it. Its foods keep their places in the text."""
    out: list[Doing] = []
    for d in doings:
        hollow = d.foods and all(m in advised for m, _ in d.foods)
        if out and (hollow or d.end - d.start < 2.5 and not any(e for _, e in d.foods)):
            last = out[-1]
            shift = len(last.foods)
            more = re.sub(r"\{(\d+)\}", lambda m: f"{{{int(m.group(1)) + shift}}}", d.text)
            last.text, last.foods, last.times = f"{last.text} {more}".strip(), last.foods + d.foods, last.times + d.times
            last.prepared, last.moves, last.end = last.prepared + d.prepared, last.moves + d.moves, max(last.end, d.end)
            if d.words and last.words and d.words[0] - last.words[1] <= 12:
                last.words = last.words[0], max(last.words[1], d.words[1])
        else:
            out.append(d)
    return out


def _show(s: RawDoing, start: float, end: float) -> tuple[float, float] | None:
    if s.show_from is None or s.show_to is None:
        return None
    a, b = max(start, s.show_from), min(end, s.show_to)
    return (a, min(b, a + SHOW_S)) if b - a >= 2 else None


# --- where one step ends and the next begins ----------------------------------------

def _breaks(words: list[Word], duration: float) -> list[tuple[float, float]]:
    """(time, how bad it is to cut there). Never inside a word; best at the end of a sentence."""
    out = [(0.0, 0.0)] + ([(words[0].start / 2, 0.0)] if words else [])
    for a, b in zip(words, words[1:]):
        pause = b.start - a.end
        bad = 0.0 if a.text.endswith(ENDS) else 2.5 if a.text.endswith(",") or pause >= 0.5 else 4.0
        out.append(((a.end + b.start) / 2 if pause > 0 else b.start, bad))
    if words:
        out.append(((words[-1].end + duration) / 2, 0.0))
    quiet = [(words[k].end, words[k + 1].start) for k in range(len(words) - 1)] if words else [(0.0, duration)]
    for a, b in [*quiet, *([(words[-1].end, duration)] if words else [])]:
        t = round(a * 2) / 2 + 0.5
        while b - a > 2 and t < b:  # in a long silence any moment will do
            out.append((t, 0.2))
            t += 0.5
    return sorted(out + [(duration, 0.0)])


def spans(doings: list[Doing], words: list[Word], events: list[Event], duration: float) -> list[tuple[float, float]]:
    """The part of the video that belongs to each step. They never overlap, and never cut a word she says.

    The words and the pictures rarely change over at the same moment, so every possible cut is given a cost: splitting a
    sentence, leaving a pour or words on the wrong side, or straying from the pictures. The cheapest wins.
    """
    if not doings:
        return []
    breaks, when = _breaks(words, duration), {e.id: e for e in events}
    opens, closes = [w.start for w in words], [w.end for w in words]

    def pours(d: Doing) -> list[Event]:
        return [when[e] for e in (*(e for _, e in d.foods), *d.moves) if e in when and d.start - 8 <= when[e].start <= d.end + 8]

    def cost(t: float, bad: float, one: Doing, two: Doing, before: list[Event], after: list[Event]) -> float:
        total = bad + 0.15 * (abs(t - one.end) + abs(t - two.start)) / 2
        total += sum(max(0.0, e.end - max(t, e.start)) for e in before)
        total += sum(max(0.0, min(t, e.end) - e.start) for e in after)
        # A pour mostly on the wrong side is worse than any awkward cut.
        total += 6 * sum((e.start + e.end) / 2 > t for e in before) + 6 * sum((e.start + e.end) / 2 < t for e in after)
        if one.words:
            total += 0.25 * max(0, one.words[1] + 1 - max(one.words[0], bisect_left(opens, t)))
        if two.words:
            total += 0.25 * max(0, min(two.words[1] + 1, bisect_right(closes, t)) - two.words[0])
        return total

    cuts = [0.0]
    for n, (one, two) in enumerate(zip(doings, doings[1:])):
        room = [(t, bad) for t, bad in breaks if t > cuts[-1] + 0.5 and t < duration] or [(min(cuts[-1] + 0.5, duration), 0)]
        sides = pours(one), pours(two)
        cuts.append(min(room, key=lambda b: (cost(*b, one, two, *sides), b[0]))[0])
    cuts.append(duration)

    out = []
    for d, low, high in zip(doings, cuts, cuts[1:]):
        starts = [d.start, *(e.start for e in pours(d))] + ([words[d.words[0]].start] if d.words else [])
        ends = [d.end, *(e.end for e in pours(d))] + ([words[d.words[1]].end] if d.words else [])
        a = max(low, outside(words, min(starts) - LEAD_S, opening=True))
        b = min(high, outside(words, max(ends) + TAIL_S, opening=False))
        out.append((a, b) if b > a else (low, high))
    return out


def outside(words: list[Word], t: float, *, opening: bool) -> float:
    """The same time, moved off any word it would cut."""
    for w in (words if not opening else reversed(words)):
        if w.start < t < w.end:
            t = w.start if opening else w.end
    return max(t, 0.0)


def best_part(d: Doing, words: list[Word], low: float, high: float) -> tuple[float, float] | None:
    """What to show of a step: the work being done, with the words that tell it when they are close enough to fit."""
    told = whole(words, d.film, low, high) if d.film else None
    if told and told[1] - told[0] > SHOW_S:  # a few words, far apart
        told = told[0], outside(words, told[0] + SHOW_S, opening=False)
    seen = (max(low, d.show[0]), min(high, d.show[1])) if d.show else None
    if seen and seen[1] - seen[0] < 2:
        seen = None
    if seen and told:
        a, b = min(seen[0], told[0]), max(seen[1], told[1])
        return (a, b) if b - a <= SHOW_S else seen
    part = seen or told
    return part if part and part[1] > part[0] else None


CLAUSE_S, SENTENCE_S, NARROW_S = 0.3, 5.0, 1.2


def whole(words: list[Word], span: tuple[int, int], low: float, high: float) -> tuple[float, float]:
    """The same words, widened so that what is heard makes sense: to the full sentence if it is close, or else to the
    nearest breath. Stays between two times."""
    a, b = span

    def opens(n: int, kinds: tuple[str, ...], pause: float) -> bool:
        return n == 0 or words[n - 1].text.endswith(kinds) or words[n].start - words[n - 1].end >= pause

    def nearest(n: int, opening: bool) -> int:
        """The closest place to open or close, at a full sentence if there is one near, else at a breath. Widening by a few
        seconds is fine; losing more than a word or two is not."""
        for kinds, pause in ((ENDS, 1.2), ((*ENDS, ","), CLAUSE_S)):
            found = []
            for k in range(len(words)):
                away = (words[k].start - words[n].start) * (-1 if opening else 1)  # positive widens
                if -NARROW_S <= away <= SENTENCE_S and (
                        opens(k, kinds, pause) if opening else k == len(words) - 1 or opens(k + 1, kinds, pause)):
                    found.append((abs(away), k))
            if found:
                return min(found)[1]
        return n

    a, b = nearest(a, True), nearest(b, False)
    b = max(a, b)
    start = max(low, (words[a - 1].end if a and words[a].start - words[a - 1].end < LEAD_S else words[a].start - LEAD_S))
    after = words[b + 1].start if b + 1 < len(words) else high
    return max(start, 0.0), min(high, max(words[b].end, min(after, words[b].end + TAIL_S)))
