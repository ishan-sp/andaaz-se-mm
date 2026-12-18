"""Orchestration: spot cues, read gestures in parallel, compose, then verify."""
import logging
import os
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor

from .agents.compose import compose
from .agents.cues import spot
from .agents.gesture import read_gesture
from .contracts import Quantity, Question, Reading, Recipe, Spotted, Word
from .transcript import frame_name
from .verify import strip_unsupported, violations

log = logging.getLogger(__name__)
VISUAL = ("vague_quantity", "gesture")


class NoSpeech(Exception):
    """The video has no recognisable speech, so there is nothing to build a recipe from."""


def frame_reader(load: Callable[[str], bytes], duration: float) -> Callable[[float], bytes]:
    """Frames exist every 0.5 s. Clamp requests to ones that exist."""
    last = max(0.0, (int(duration * 2) - 1) / 2)
    return lambda t: load(frame_name(min(max(t, 0.0), last)))


def _finalise(recipe: Recipe, words: list[Word], spotted: Spotted, title: str) -> Recipe:
    """Times and questions come from code, never from the model."""
    spans = {s.id: (words[s.first_word].start, words[s.last_word].end) for s in spotted.steps}
    cues = {c.id: c for c in spotted.cues}
    recipe.title = title
    for step in recipe.steps:
        step.start, step.end = spans.get(step.id, (0.0, 0.0))
        step.reference_frame = step.end if step.id in spans else None
    recipe.questions = [
        Question(id=f"q-{i.cue_id}", cue_id=i.cue_id, prompt=f"How much {i.name} did she add here?",
                 start=words[cues[i.cue_id].first_word].start, end=words[cues[i.cue_id].last_word].end)
        for i in recipe.ingredients if i.quantity.source == "unknown" and i.cue_id in cues
    ]
    return recipe


def run_agents(words: list[Word], duration: float, frames: Callable[[float], bytes],
               measures: dict[str, float], title: str) -> Recipe:
    spotted = spot(words)

    def read(cue):
        try:
            return read_gesture(cue, words, duration, frames, measures)
        except Exception:
            log.exception("gesture read failed for cue %s", cue.id)
            return Reading(cue_id=cue.id, quantity=Quantity(source="unknown"), confidence=0,
                           observation="could not read", frame_times=[])

    limit = int(os.environ.get("MAX_CUES", "25"))
    visual = [c for c in spotted.cues if c.kind in VISUAL][:limit]
    with ThreadPoolExecutor(max_workers=4) as pool:
        readings = list(pool.map(read, visual))

    feedback: list[str] = []
    for _ in range(3):
        recipe = _finalise(compose(words, spotted, readings, title, feedback), words, spotted, title)
        feedback = violations(recipe, spotted.cues, readings)
        if not feedback:
            return recipe
    recipe = strip_unsupported(recipe, spotted.cues, readings)
    recipe.steps = [s for s in recipe.steps if s.end > s.start]
    return _finalise(recipe, words, spotted, title)
