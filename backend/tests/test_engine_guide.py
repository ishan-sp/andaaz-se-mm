"""One action is one entry, kitchen units, what surrounds the steps, and the box that finds, answers and fixes."""
from types import SimpleNamespace

import pytest

from andaaz import sample
from andaaz.contracts import Quantity, Word
from andaaz.engine import assistant, corrections, guide, measure, questions, story
from andaaz.engine.annotate import _mention
from andaaz.engine.contracts import Event, Item, Laid, RawAmount, RawHelp, RawMention, RawSpread
from andaaz.engine.numbers import count, kitchen, show
from andaaz.engine.reconcile import reconcile


def add(n, start, end, name):
    return Event(id=f"e{n}", kind="add", start=start, end=end, ingredient=name, confidence=0.95, frames=[start, end])


class Fake:
    def __init__(self, answer):
        self.answer, self.prompts = answer, []

    def ask(self, role, system, prompt, schema, **kwargs):
        self.prompts.append(prompt)
        if isinstance(self.answer, Exception):
            raise self.answer
        return self.answer


@pytest.fixture
def tl():
    return sample.timeline()


# --- one action, one entry ---------------------------------------------------------

def test_one_bowl_tipped_three_times_is_one_moment(tl):
    """The real clip: carrots at 11-12, 14.5-17 and 17.5-18.5 s."""
    events = [add(1, 11, 12, "carrot"), add(2, 14.5, 17, "carrot"), add(3, 17.5, 18.5, "carrot")]
    items = reconcile([], events)
    made = story.build(tl.model_copy(update={"items": items, "events": events, "mentions": [], "steps": [],
                                             "questions": []}))
    assert [(c.start, c.end) for c in made.chapters if c.kind == "add"] == [(11, 18.5)]
    assert len(made.additions) == 1 and made.additions[0].pours == 3


def test_the_same_thing_after_something_else_is_a_new_addition():
    items = reconcile([], [add(1, 10, 11, "ghee"), add(2, 13, 14, "carrot"), add(3, 16, 17, "ghee")])
    assert [i.name for i in items] == ["ghee", "carrot", "ghee"]


def test_the_amount_is_judged_after_the_last_pour():
    events = [add(1, 11, 12, "carrot"), add(2, 14.5, 17, "carrot"), add(3, 17.5, 18.5, "carrot")]
    models = Fake(RawAmount(visible=True, low=400, high=600, unit="g", scale_reference="pan", confidence=0.9))
    out, _ = measure.measure(reconcile([], events), [], events, lambda t: b"", 27.5, {}, lambda q, n: None, models)
    assert max(out[0].evidence_frames) == 20.5 and "11.0-18.5s, in 3 part(s)" in models.prompts[0][0]["text"]


@pytest.mark.parametrize("low, high, unit, text", [
    (6.5, 10, "ml", "1½–2 tsp"), (28, 45, "ml", "2–3 tbsp"), (190, 260, "ml", "190–250 ml"),
    (297, 512, "g", "300–500 g"), (750, 1250, "g", "0.75–1.25 kg"), (0.4, 0.8, "cup", "½–¾ cup"), (2.6, 3.4, "pieces", "3 pieces")])
def test_estimates_are_said_the_way_a_cook_would(low, high, unit, text):
    assert show(kitchen(Quantity(source="seen", low=low, high=high, unit=unit))) == text


def test_what_she_said_is_never_rounded():
    q = Quantity(source="heard", low=6.5, high=6.5, unit="ml")
    assert kitchen(q) == q


# --- her way -----------------------------------------------------------------------

def note(kind, text, gloss, **extra):
    words = [Word(i=n, text=w, start=n, end=n + 0.5, confidence=0.9) for n, w in enumerate(text.split())]
    return _mention(RawMention(kind=kind, first_word=0, last_word=len(words) - 1, gloss=gloss, **extra), words, 60)


def test_a_tip_keeps_her_words_and_cannot_add_a_number():
    tip = note("tip", "dheere daalna warna phat jayega", "Pour slowly or it splits.")
    assert tip.gloss == "Pour slowly or it splits." and tip.quote.startswith("dheere")
    assert note("tip", "dheere daalna", "Pour for 5 minutes.") is None
    assert note("tip", "dheere daalna", None) is None


def test_waiting_until_hot_is_a_sign_not_a_flame():
    """Seen on the real clip."""
    assert note("heat", "jab achhe se garam ho jaye", "until hot").kind == "doneness"
    assert note("heat", "dheemi aanch par", "low heat").kind == "heat"


@pytest.mark.parametrize("text, n", [("chaar logon ke liye", 4), ("6 people", 6), ("sab ke liye", None),
                                     ("do ya teen log", None), ("aadha", None)])
def test_people_served_is_read_by_code(text, n):
    assert count(text) == n


def test_the_sample_tells_everything_in_one_place(tl):
    s = story.build(tl)
    assert s.glance.minutes == 5 and s.glance.serves == 4 and s.glance.covers == "stops_early"
    assert next(i for i in s.ingredients if i.name == "carrot").preparation == "grated"
    assert s.steps[0].heat == "low heat" and s.tips[0].step_id == "s3"
    assert [w.name for w in s.waiting] == ["khoya"]  # the rest of the counter went in
    assert s.help.problems and "heavy pan" in s.tools


# --- the counter, and kitchen help ---------------------------------------------------

def test_the_counter_is_read_before_cooking_starts():
    seen = []
    raw = RawSpread(laid_out=[{"ingredient": "mawa", "preparation": "Crumbled", "picture": 1, "confidence": 0.9},
                              {"ingredient": "sugar", "picture": 1, "confidence": 0.4},
                              {"ingredient": "milk", "picture": 99, "confidence": 0.9}], tools=["Deep pan", "deep pan"])
    laid, tools = guide.spread(lambda t: seen.append(t) or b"", [add(1, 8, 9, "ghee")], 27.5, "halwa", Fake(raw))
    assert [(x.name, x.preparation, x.frame) for x in laid] == [("khoya", "crumbled", 0.0)] and tools == ["deep pan"]
    assert sum(t < 8 for t in seen) == 5


def test_things_on_the_counter_are_offered_as_names(tl):
    q = next(q for q in story.build(tl).questions if q.kind == "what_was_this")
    assert [o.label for o in q.options] == ["khoya"]
    assert questions.build([Item(id="i1", group="silent", name=None, start=1, end=2, event_ids=["e1"])], [],
                           [Laid(name="sugar", frame=0)])[0].options == ["sugar"]


def test_kitchen_help_is_checked_and_optional(tl):
    raw = RawHelp(covers="whole", missing="x", minutes_low=60, minutes_high=30, serves_low=2, serves_high=4,
                  problems=[{"step": "s99", "problem": "a", "rescue": "b"}],
                  swaps=[{"ingredient": "ghee", "instead": "butter"}, {"ingredient": "truffle", "instead": "mushroom"}])
    made = guide.kitchen_help("t", [("s1", "x")], tl.items, [], "", Fake(raw))
    assert made.missing is None and made.minutes_low is None and made.serves_high == 4
    assert made.problems[0].step is None and [s.ingredient for s in made.swaps] == ["ghee"]
    assert guide.kitchen_help("t", [], tl.items, [], "", Fake(RuntimeError())) is None
    assert guide.spread(lambda t: b"", [], 10, "t", Fake(RuntimeError())) == ([], [])


# --- one box --------------------------------------------------------------------------

def ask(tl, asked, at=50, **raw):
    def models():
        assert raw, "the model should not be needed"
        return Fake(assistant.RawReply(**raw))
    return assistant.ask(tl, asked, at, models)


@pytest.mark.parametrize("text", ["sugar was 3 spoons, not 2", "cheeni teen chammach thi", "3 spoons sugar"])
def test_a_spoken_fix_becomes_an_edit_without_a_model(tl, text):
    r = ask(tl, text)
    assert r.kind == "change" and (r.change.low, r.change.unit) == (3, "spoon") and r.text == "sugar: 3 spoon"
    fixed = corrections.apply(tl, r.change)
    assert next(i for i in fixed.items if i.name == "sugar").quantity.source == "confirmed"


def test_finding_a_moment_needs_no_model(tl):
    assert [m.start for m in ask(tl, "when does the doodh go in?").moments] == [45, 60]


def test_it_asks_which_one_instead_of_guessing(tl):
    r = ask(tl, "ghee was 4 tbsp")
    assert r.kind == "unclear" and len(r.moments) == 2 and r.change is None


def test_answers_say_where_they_come_from(tl):
    base = {"kind": "answer", "source": "recipe"}
    assert ask(tl, "why slowly?", text="Pour slowly or it splits.", refs=["s3"], **base).source == "recipe"
    assert ask(tl, "why slowly?", text="Pour slowly or it splits.", refs=["s99"], **base).source == "kitchen"
    assert ask(tl, "how hot?", text="About 180 degrees.", refs=["s3"], **base).source == "kitchen"  # not in the recipe


@pytest.mark.parametrize("change", [
    {"op": "reject", "item_id": "i99"}, {"op": "set_amount", "item_id": "i1", "low": 5, "high": 1, "unit": "cup"},
    {"op": "rename", "item_id": "i1"}])
def test_an_edit_that_does_not_fit_is_never_offered(tl, change):
    assert ask(tl, "please fix 5 things", kind="change", change=change).kind == "unclear"


def test_an_amount_the_person_never_gave_is_refused(tl):
    r = ask(tl, "the elaichi is wrong", kind="change",
            change={"op": "set_amount", "item_id": "i6", "low": 2, "high": 2, "unit": "tsp"})
    assert r.kind == "unclear" and "How much" in r.text


def test_a_missing_ingredient_goes_in_at_the_moment_on_screen(tl):
    r = ask(tl, "she also put almonds here", at=119.5, kind="change", change={"op": "add", "name": "almond"})
    assert (r.change.start, r.change.end) == (119.5, 120)
    assert SimpleNamespace(**r.model_dump()).kind == "change"


def test_also_means_a_missing_ingredient_here(tl):
    """Both seen when a real model answered."""
    r = ask(tl, "she also put some badam here", at=26)
    assert r.kind == "change" and (r.change.op, r.change.name, r.change.start) == ("add", "almond", 26)
    assert r.text == "almond added"
    reply = ask(tl, "how long?", kind="answer", text="Five minutes (step s2), then s3.")
    assert reply.text == "Five minutes (step 2), then step 3."
