"""Provenance rules: a number appears only if its evidence supports it."""
from .contracts import Cue, Quantity, Reading, Recipe


def _supported(ing, cues: dict, readings: dict) -> bool:
    q = ing.quantity
    if q.source == "unknown":
        return True
    cue = cues.get(ing.cue_id)
    if cue is None:
        return False
    if q.source == "heard":
        return cue.kind == "spoken_quantity"
    if q.source == "seen":
        r = readings.get(ing.cue_id)
        return r is not None and r.quantity == q
    return False  # "confirmed" only comes from the answers API


def violations(recipe: Recipe, cues: list[Cue], readings: list[Reading]) -> list[str]:
    c, r = {x.id: x for x in cues}, {x.cue_id: x for x in readings}
    out = [f"unsupported quantity for {i.name}" for i in recipe.ingredients if not _supported(i, c, r)]
    out += [f"step {s.id} has no time span" for s in recipe.steps if s.end <= s.start]
    out += [f"step {s.id} cites unknown cue" for s in recipe.steps if set(s.cue_ids) - set(c)]
    return out


def strip_unsupported(recipe: Recipe, cues: list[Cue], readings: list[Reading]) -> Recipe:
    c, r = {x.id: x for x in cues}, {x.cue_id: x for x in readings}
    for i in recipe.ingredients:
        if not _supported(i, c, r):
            i.quantity = Quantity(source="unknown")
    return recipe
