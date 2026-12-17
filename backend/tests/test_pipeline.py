from andaaz import pipeline
from andaaz.agents.cues import validate_spans
from andaaz.contracts import (Cue, Ingredient, Quantity, Reading, Recipe, Spotted, Step, StepSpan, Word)

WORDS = [Word(i=i, text=t, start=i * 1.0, end=i * 1.0 + 0.5, confidence=1) for i, t in
         enumerate(["thoda", "sa", "ghee", "daalo"])]
SPOTTED = Spotted(steps=[StepSpan(id="s1", first_word=0, last_word=3)],
                  cues=[Cue(id="c1", kind="vague_quantity", first_word=0, last_word=1, ingredient="ghee")])


def test_invalid_spans_are_dropped():
    bad = Spotted(steps=[StepSpan(id="s", first_word=3, last_word=1)],
                  cues=[Cue(id="c", kind="gesture", first_word=0, last_word=99)])
    assert validate_spans(bad, 4) == Spotted(steps=[], cues=[])


def composed(quantity):
    return Recipe(title="x", ingredients=[Ingredient(name="ghee", quantity=quantity, cue_id="c1")],
                  steps=[Step(id="s1", instruction="Add ghee.", start=999, end=999)])


def test_failed_reading_becomes_unknown_with_a_question(monkeypatch):
    def boom(*a):
        raise RuntimeError("model down")

    monkeypatch.setattr(pipeline, "spot", lambda words: SPOTTED)
    monkeypatch.setattr(pipeline, "read_gesture", boom)
    invented = Quantity(source="seen", low=1, high=2, unit="tbsp")
    calls = []
    monkeypatch.setattr(pipeline, "compose", lambda *a: calls.append(a) or composed(invented))

    recipe = pipeline.run_agents(WORDS, 10.0, lambda t: b"", {}, "Halwa")

    assert len(calls) == 3  # first try plus two revisions
    assert recipe.ingredients[0].quantity.source == "unknown"
    assert (recipe.steps[0].start, recipe.steps[0].end) == (0.0, 3.5)  # from words, not the model
    assert recipe.questions[0].cue_id == "c1"
    assert recipe.title == "Halwa"


def test_cue_limit_bounds_model_calls(monkeypatch):
    many = Spotted(steps=SPOTTED.steps, cues=[Cue(id=f"c{n}", kind="gesture", first_word=0, last_word=1)
                                              for n in range(40)])
    seen = []

    def read(cue, *a):
        seen.append(cue.id)
        return Reading(cue_id=cue.id, quantity=Quantity(source="unknown"), confidence=0,
                       observation="", frame_times=[])

    monkeypatch.setenv("MAX_CUES", "5")
    monkeypatch.setattr(pipeline, "spot", lambda words: many)
    monkeypatch.setattr(pipeline, "read_gesture", read)
    monkeypatch.setattr(pipeline, "compose", lambda *a: Recipe(title="x", ingredients=[], steps=[]))
    pipeline.run_agents(WORDS, 10.0, lambda t: b"", {}, "Halwa")
    assert len(seen) == 5


def test_frame_reader_clamps_to_the_last_frame():
    asked = []
    frames = pipeline.frame_reader(lambda name: asked.append(name) or b"jpg", duration=3.0)
    frames(99.0)
    frames(-1)
    assert asked == ["000002500.jpg", "000000000.jpg"]


def test_narrow_step_spans_are_stretched_to_cover_the_commentary():
    narrow = Spotted(steps=[StepSpan(id="s2", first_word=9, last_word=9), StepSpan(id="s1", first_word=5, last_word=5)],
                     cues=[])
    out = validate_spans(narrow, 12)
    assert [(s.id, s.first_word, s.last_word) for s in out.steps] == [("s1", 0, 8), ("s2", 9, 11)]
