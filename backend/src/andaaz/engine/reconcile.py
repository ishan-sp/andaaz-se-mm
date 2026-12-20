"""Joins what was said with what was seen. Pure code: same input, same answer."""
import math
import re

from ..contracts import Quantity
from .contracts import Event, Item, Mention
from .numbers import show

ACCEPT = 0.25  # weakest score that still counts as the same moment
MARGIN = 0.15  # a win narrower than this is a guess, so it is marked
REPEAT_S = 10.0  # pours this close together are one addition
NEAR_S = 15.0  # an amount said this close to the pour is about that pour
TWO_AMOUNTS = "She said two different amounts."

ALIASES = {alias: name for name, aliases in {
    "milk": "doodh dudh", "sugar": "cheeni chini shakkar", "ghee": "clarified butter", "carrot": "gajar",
    "cardamom": "elaichi", "salt": "namak", "water": "pani paani", "khoya": "mawa khoa", "cashew": "kaju",
    "almond": "badam", "raisin": "kishmish", "saffron": "kesar", "pistachio": "pista", "jaggery": "gud gur",
    "turmeric": "haldi", "cumin": "jeera zeera", "coriander": "dhania", "onion": "pyaz pyaaz", "tomato": "tamatar",
    "chilli": "chili mirch", "ginger": "adrak", "garlic": "lahsun", "oil": "tel", "yogurt": "dahi curd yoghurt",
    "curry leaf": "karipatta kadipatta", "poha": "avalakki", "coconut": "nariyal",
    "peanut": "moongphali mungfali groundnut", "mustard seed": "rai", "cucumber": "kheera kakdi", "lemon juice": "nimbu",
    "flour": "atta maida", "semolina": "suji sooji rava", "rice": "chawal",
}.items() for alias in ([aliases] if name == "ghee" else aliases.split())} | {
    # Two English names for one food. Different foods stay apart: milk powder is not milk.
    "curry leave": "curry leaf", "green chili": "green chilli", "red chili": "red chilli", "curry leaves": "curry leaf",
    "flattened rice": "poha", "beaten rice": "poha", "cumin seed": "cumin", "mustard": "mustard seed",
    "cashew nut": "cashew", "desi ghee": "ghee", "full fat milk": "milk", "full cream milk": "milk", "whole milk": "milk",
    "green cardamom": "cardamom", "cardamom pod": "cardamom", "green cardamom pod": "cardamom", "cardamon": "cardamom", "saffron strand": "saffron",
    "saffron thread": "saffron", "almond flake": "almond", "golden raisin": "raisin", "carrot shred": "carrot",
    "white sugar": "sugar", "dried milk solid": "khoya", "milk solid": "khoya", "granulated sugar": "sugar", "black peppercorn": "black pepper", "peppercorn": "black pepper"}
LOOKS = {name.replace("_", " "): look for look, names in {
    "white liquid": "milk cream yogurt", "white powder": "sugar salt flour milk_powder",
    "clear liquid": "water", "fat": "ghee oil butter", "nuts": "cashew almond pistachio raisin nut dry_fruit",
    "pale solid": "khoya paneer", "small spice": "cardamom cumin saffron",
    "powdered spice": "turmeric chilli coriander garam_masala cardamom_powder",
}.items() for name in names.split()}
DESCRIPTORS = {"grated", "chopped", "sliced", "crushed", "fresh", "hot", "warm", "cold", "powdered", "ground", "whole",
               "diced", "shredded", "roasted", "boiled", "some", "the", "more"}


# Models hedge and describe: "ghee or oil", "white liquid (milk) poured from a bowl". Only the food is its name.
AFTER_NAME = re.compile(r"\b(?:or|poured|being|from|into|in|on|with)\b|[/,;]")
LOOK_ONLY = set("white yellow red brown pale dark light clear golden orange green black creamy "
                "liquid powder substance solid lump mixture paste spice".split())


def canonical(name: str | None) -> str | None:
    """The food's plain name, or None if nothing names a food."""
    text = (name or "").lower()
    for part in [re.sub(r"\([^)]*\)?", " ", text), *re.findall(r"\(([^)]*)", text)]:
        if found := _plain(AFTER_NAME.split(part)[0]):
            return found
    return None


def _plain(name: str) -> str | None:
    words = [w for w in re.findall(r"[^\W\d_]+", name) if w not in DESCRIPTORS]
    text = " ".join(words)
    if text == "orange":  # the only fruit that is also a colour
        return text
    if text in {"", "unknown", "unclear", "something", "ingredient", "none", "null"} or {w.removesuffix("s") for w in words} <= LOOK_ONLY:
        return None
    for candidate in (text, text.removesuffix("s"), text.removesuffix("es")):
        if candidate in ALIASES:
            return ALIASES[candidate]
        if candidate in LOOKS or candidate in ALIASES.values():
            return candidate
    if text.endswith(" leaves"):
        return text.removesuffix("leaves") + "leaf"
    return text[:-1] if text.endswith("s") and not text.endswith("ss") and len(text) > 3 else text


def identity(mention: Mention, event: Event) -> float:
    said, seen = canonical(mention.ingredient), canonical(event.ingredient)
    if said is None:
        return 0.0
    if seen is None:  # something went in, but the video alone cannot say what
        return 0.5
    if said == seen:
        return 1.0
    if set(said.split()) & set(seen.split()):
        return 0.8
    look = LOOKS.get(said)
    return 0.5 if look and look == LOOKS.get(seen) else 0.0


def gap(mention: Mention, event: Event) -> float:
    """Seconds from the words to the event. Negative means the event came first."""
    if event.start > mention.end:
        return event.start - mention.end
    if event.end < mention.start:
        return event.end - mention.start
    return 0.0


def time_prior(tense: str, d: float) -> float:
    if tense == "now":
        return math.exp(-((d / 4) ** 2) / 2)
    if tense == "upcoming":
        return math.exp(-max(d, 0) / 45) if d >= -2 else 0.0
    if d > 2:
        return 0.0
    decay = math.exp(-abs(d) / 180)
    return max(0.3, decay) if tense == "afterthought" else decay


def score(mention: Mention, event: Event) -> float:
    if event.mention_id:  # the reading saw the words and the pictures together, so this link is not a guess
        return 1.0 if event.mention_id == mention.id else 0.0
    same = identity(mention, event)
    prior = time_prior(mention.tense, gap(mention, event))
    if same >= 0.8:  # the model may tag the tense wrongly; a sure name still deserves a (marked) look
        prior = max(prior, 0.3)
    return same * prior * (0.5 + 0.5 * event.confidence)


def _assign(mentions: list[Mention], events: list[Event]) -> dict[str, str]:
    """Stable matching. An event holds several mentions only if they name the same ingredient."""
    linked = {e.mention_id for e in events}
    table = {m.id: sorted(((score(m, e), e.id) for e in events if m.id not in linked or e.mention_id == m.id),
                          key=lambda x: (-x[0], x[1])) for m in mentions}
    by_id = {m.id: m for m in mentions}
    held: dict[str, list[tuple[float, str]]] = {}
    queue = [m.id for m in mentions]
    turn = dict.fromkeys(queue, 0)
    while queue:
        mid = queue.pop(0)
        while turn[mid] < len(table[mid]):
            s, eid = table[mid][turn[mid]]
            turn[mid] += 1
            if s < ACCEPT:
                turn[mid] = len(table[mid])
                break
            rivals = held.setdefault(eid, [])
            if not rivals or canonical(by_id[rivals[0][1]].ingredient) == canonical(by_id[mid].ingredient):
                rivals.append((s, mid))
                break
            if s > max(r[0] for r in rivals):
                queue += [r[1] for r in rivals]
                held[eid] = [(s, mid)]
                break
    return {mid: eid for eid, rows in held.items() for _, mid in rows}


def also_said(q: Quantity) -> str:
    return f"She also said {show(q)} at another point."


def _heard(mentions: list[Mention], event: Event) -> tuple[Quantity, str | None, list[Quantity]]:
    """What she said while pouring beats a recap. Two amounts at the pour are never picked between."""
    def distinct(ms):
        return list({m.heard.model_dump_json(): m.heard for m in ms if m.heard}.values())

    everywhere = distinct(mentions)
    amounts = distinct([m for m in mentions if abs(gap(m, event)) <= NEAR_S]) or everywhere
    if not amounts:
        return Quantity(source="unknown"), None, []
    if len(amounts) > 1:
        return Quantity(source="unknown"), TWO_AMOUNTS, amounts
    others = [q for q in everywhere if q != amounts[0]]
    return amounts[0], also_said(others[0]) if others else None, []


def corrected(mentions: list[Mention]) -> tuple[list[Mention], dict[str, str]]:
    """She sometimes names the wrong food or amount and puts it right later. Her earlier words then mean what she
    meant, so they still say when it went in. Returns the mentions as meant, and a note for each one changed."""
    out, notes = [m.model_copy() for m in mentions], {}
    for fix in sorted((m for m in out if m.takes_back and m.kind == "ingredient"), key=lambda m: m.start):
        wrong, right = canonical(fix.takes_back), canonical(fix.ingredient)
        before = [m for m in out if m.kind == "ingredient" and m is not fix and m.start <= fix.start
                  and canonical(m.ingredient) == wrong]
        said = [m for m in before if m.polarity != "not_added"]
        if not said:
            continue
        slip = max(said, key=lambda m: m.start)
        if wrong != right:
            slip.ingredient, notes[slip.id] = fix.ingredient, f"She said {wrong}, then corrected it to {right}."
            # "Doodh nahi" belongs to the correction. It is not a rule against milk.
            for m in out:
                if m.polarity == "not_added" and canonical(m.ingredient) == wrong and abs(m.start - fix.start) <= NEAR_S:
                    m.ingredient, m.polarity, m.tense, m.heard = fix.ingredient, "added", fix.tense, None
        elif slip.heard and fix.heard and slip.heard != fix.heard:
            notes[slip.id] = f"She first said {show(slip.heard)}, then corrected it to {show(fix.heard)}."
        if wrong != right:
            slip.heard = None  # "one litre" was said of the wrong food
        elif fix.heard:
            slip.heard, slip.unclear = fix.heard, fix.unclear
    return out, notes


def _polarity(mentions: list[Mention]) -> str:
    kinds = {m.polarity for m in mentions if not m.advised}
    return "optional" if kinds == {"optional"} else "added"


def reconcile(mentions: list[Mention], events: list[Event]) -> list[Item]:
    mentions, slips = corrected(mentions)
    said = [m for m in mentions if m.kind == "ingredient" and m.polarity != "not_added"]
    denied = [m for m in mentions if m.kind == "ingredient" and m.polarity == "not_added"]
    adds = sorted((e for e in events if e.kind == "add"), key=lambda e: (e.start, e.id))
    linked = {m.id: e.id for e in adds for m in said if e.mention_id == m.id}
    # Words she took back belong to the moment of the food she meant, and to no other.
    follows = {m.id: linked[o.id] for m in said if m.id in slips and m.id not in linked for o in said
               if o.id in linked and canonical(o.ingredient) == canonical(m.ingredient)}
    chosen = _assign([m for m in said if m.id not in follows], adds) | follows
    by_event = {e.id: [m for m in said if chosen.get(m.id) == e.id] for e in adds}
    items: list[Item] = []

    for e in adds:
        ms = by_event[e.id]
        quantity, conflict, options = _heard(ms, e)
        rivals = []
        for m in ms:
            own = score(m, e)
            if e.mention_id:
                continue
            rivals += [o.id for o in adds if o.id != e.id and score(m, o) >= ACCEPT and own - score(m, o) < MARGIN]
            # Accepted only because the name fits: the timing disagrees, so say so.
            if time_prior(m.tense, gap(m, e)) < 0.1:
                conflict = conflict or "The words and the video disagree about when."
        name = canonical(ms[0].ingredient) if ms else canonical(e.ingredient)
        conflict = next((slips[m.id] for m in ms if m.id in slips), conflict)
        if ms and not conflict and e.confidence >= 0.9 and canonical(e.ingredient) and identity(ms[0], e) == 0.5:
            conflict = f"She said {name}. In the video it looks more like {canonical(e.ingredient)}."
        items.append(Item(id="", group="matched" if ms else "silent", name=name, start=e.start, end=e.end,
                          mention_ids=[m.id for m in ms], event_ids=[e.id], confidence=e.confidence,
                          polarity=_polarity(ms) if ms else "added", quantity=quantity, conflict=conflict,
                          heard_options=options,
                          ambiguous_with=sorted(set(rivals))))

    items = merge_repeats(items)

    for m in said:
        if m.id in chosen:
            continue
        name = canonical(m.ingredient)
        home = min((i for i in items if i.name == name and i.name), key=lambda i: abs(i.start - m.start), default=None)
        if home and (m.heard is None or home.quantity == m.heard):  # repeats something already placed
            home.mention_ids.append(m.id)
            continue
        same = [i for i in items if i.name == name]
        recap = m.tense in ("earlier", "afterthought") or all(m.end < i.start for i in same)
        if home and recap:  # a list at the start or a summary at the end is not another pour
            home.mention_ids.append(m.id)
            if home.quantity.source == "unknown" and not home.heard_options and len(same) == 1:
                home.quantity = m.heard
            else:
                home.conflict = home.conflict or also_said(m.heard)
            continue
        items.append(Item(id="", group="unseen", name=name, start=m.start, end=m.end, mention_ids=[m.id],
                          polarity=m.polarity, quantity=m.heard or Quantity(source="unknown"), conflict=slips.get(m.id)))

    for m in denied:
        name = canonical(m.ingredient)
        for i in items:
            if name and i.name == name:
                i.conflict = "She also said not to add this."
        items.append(Item(id="", group="unseen", name=name, start=m.start, end=m.end, mention_ids=[m.id],
                          polarity="not_added"))

    by_id = {m.id: m for m in mentions}
    for i in items:
        i.advised = bool(i.mention_ids) and all(by_id[m].advised for m in i.mention_ids)
        if i.advised:
            i.polarity = "added"
        said_so = [by_id[m] for m in i.mention_ids if by_id[m].heard and by_id[m].heard == i.quantity]
        if said_so and all(m.unclear for m in said_so):
            i.doubt = "unclear"
    return number(items)


def number(items: list[Item]) -> list[Item]:
    items.sort(key=lambda i: (i.start, i.end, i.mention_ids, i.event_ids))
    for n, item in enumerate(items, 1):
        item.id = f"i{n}"
    return items


def merge_repeats(items: list[Item]) -> list[Item]:
    out: list[Item] = []
    for item in items:
        last = next((i for i in reversed(out) if i.name == item.name), None)
        if last and any(i.name and i.name != item.name and i.event_ids and last.end < i.start < item.start for i in out):
            last = None  # something else went in between, so this is a new addition
        if (last and item.name and item.group == "silent" and item.start - last.end <= REPEAT_S) or (
                last and item.name and last.group == "silent" and item.start - last.end <= REPEAT_S):
            if last.group == "silent" and item.group == "matched":
                last.group, last.quantity, last.conflict = "matched", item.quantity, item.conflict
                last.heard_options = item.heard_options
                last.polarity, last.ambiguous_with = item.polarity, item.ambiguous_with
                # The moment that fits her words decides where and how it is measured, not an earlier glimpse.
                last.start, last.event_ids, item.event_ids = item.start, item.event_ids, last.event_ids
            last.end = max(last.end, item.end)
            last.confidence = max(last.confidence, item.confidence)
            last.event_ids += item.event_ids
            last.mention_ids += item.mention_ids
            last.ambiguous_with = [e for e in last.ambiguous_with if e not in last.event_ids]
        else:
            out.append(item)
    return out
