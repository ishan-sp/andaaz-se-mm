"""Finds the foods the first two looks could not place, or placed on top of each other."""
import logging
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor

from .contracts import Event, Mention, Pour
from .scan import close_look

log = logging.getLogger(__name__)
MAX_LOOKS, LONGEST_S = 3, 26.0
BEFORE_S, AFTER_S = 14.0, 8.0  # a voice recorded afterwards usually runs late, seldom early
BACKED, FOUND, CLAIMED, GUESS = 0.95, 0.85, 0.6, 0.55  # a guess nobody spoke of is asked about, not used
# agreement decides how sure we are, never a model's own number


def settle(order: list[tuple[str | None, str | None]], mentions: list[Mention], events: list[Event], pours: list[Pour],
           frame: Callable[[float], bytes], last_frame: float, models) -> tuple[list[Event], list[str]]:
    """`order` is every food as (mention, event) in the order the reading tells them. A food is placed when the blind scan
    saw a pour for it and nobody else claims that pour. The rest get a closer look at the stretch between their
    placed neighbours, and are matched to what is seen there in the order she names them."""
    events = [e.model_copy(deep=True) for e in events]
    said, seen = {m.id: m for m in mentions}, {e.id: e for e in events}
    claims: dict[str, int] = {}
    for e in events:
        if e.pour:
            claims[e.pour] = claims.get(e.pour, 0) + 1
    rows = [(m, e) for m, e in order if (m in said or e in seen) and not (m in said and said[m].advised)]

    def placed(e: str | None) -> bool:
        return e in seen and bool(seen[e].pour) and claims[seen[e].pour] == 1

    for m, e in rows:
        if e in seen:
            seen[e].confidence = BACKED if placed(e) else CLAIMED if m in said else GUESS
    groups: list[list[int]] = []
    for n, (_, e) in enumerate(rows):
        if not placed(e):
            if groups and groups[-1][-1] == n - 1:
                groups[-1].append(n)
            else:
                groups.append([n])

    def stretch(group: list[int]) -> list[float] | None:
        """From the last placed food to the next one, or as much of that as is near the words."""
        before = [seen[e].end for _, e in rows[:group[0]] if placed(e)]
        after = [seen[e].start for _, e in rows[group[-1] + 1:] if placed(e)]
        low, high = max(before, default=0.0) + 0.5, min((t for t in after if t > max(before, default=0.0)), default=last_frame)
        near = [t for n in group for t in (
            [said[rows[n][0]].start] if rows[n][0] in said else []) + ([seen[rows[n][1]].start] if rows[n][1] in seen else [])]
        low, high = max(low, min(near) - BEFORE_S), min(high, max(near) + AFTER_S)
        high = min(high, low + LONGEST_S, last_frame)
        times = [k / 2 for k in range(int(low * 2), int(high * 2) + 1)]
        return times if len(times) >= 4 else None

    def look(group: list[int]) -> list[Pour]:
        times = stretch(group)
        names = [said[m].ingredient if m in said else seen[e].ingredient for m, e in (rows[n] for n in group)]
        if not times:
            return []
        try:
            return close_look(times, frame, models, {"waiting": [n or "an unnamed food" for n in names]})
        except Exception as exc:
            log.warning("close look failed: %s", type(exc).__name__)
            return []

    # The ones that matter most first: something she said that nobody has seen yet.
    groups.sort(key=lambda g: (all(rows[n][1] in seen for n in g), -len(g), g[0]))
    notes = [f"{len(groups) - MAX_LOOKS} moments were not looked at again."] if len(groups) > MAX_LOOKS else []
    with ThreadPoolExecutor(max_workers=MAX_LOOKS) as pool:
        answers = list(pool.map(look, groups[:MAX_LOOKS]))
    # A pour the reading already explained, by a food or as water or a mixture being moved, is not free.
    taken = [seen[e] for _, e in rows if placed(e)] + [e for e in events if e.kind == "transfer"]
    for group, found in zip(groups, answers):
        free = [p for p in found if not any(p.start <= t.end + 0.5 and p.end >= t.start - 0.5 for t in taken)]
        when = [said[rows[n][0]].start if rows[n][0] in said else seen[rows[n][1]].start for n in group]
        for n, p in in_order(when, free):
            mid, eid = rows[group[n]]
            if eid not in seen:
                event = Event(id=f"e{1 + max((int(e.id[1:]) for e in events), default=0)}", kind="add", start=p.start,
                              end=p.end, ingredient=said[mid].ingredient, confidence=FOUND, mention_id=mid)
                events.append(event)
            else:
                event = seen[eid]
            event.start, event.end, event.confidence = p.start, p.end, FOUND
            event.look, event.pour = p.look or p.out_of, None
            event.frames = [p.start + k / 2 for k in range(int((p.end - p.start) * 2) + 1)]
            event.detectors = sorted({*event.detectors, "close"})
    return events, notes


def in_order(when: list[float], found: list[Pour]) -> list[tuple[int, Pour]]:
    """Gives each waiting food a moment, keeping both orders. Something seen falling counts for more than something only
    held over the pan, and of two equal moments the one nearer her words wins."""
    best: dict[tuple[int, int], tuple[float, list]] = {}

    def solve(i: int, j: int) -> tuple[float, list]:
        if i == len(when) or j == len(found):
            return 0.0, []
        if (i, j) not in best:
            worth = found[j].sure - 0.005 * abs(found[j].start - when[i])
            rest = solve(i + 1, j + 1)
            best[i, j] = max((worth + rest[0], [(i, found[j]), *rest[1]]), solve(i + 1, j), solve(i, j + 1), key=lambda x: x[0])
        return best[i, j]

    return solve(0, 0)[1]
