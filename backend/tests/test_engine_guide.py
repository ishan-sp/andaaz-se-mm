"""One action is one entry, kitchen units, what surrounds the steps, and the box that finds, answers and fixes."""
from types import SimpleNamespace

import pytest

from andaaz import sample
from andaaz.contracts import Quantity, Word
from andaaz.engine import assistant, corrections, guide, measure, questions, story
from andaaz.engine.story import build
from andaaz.engine.align import align
from andaaz.engine.contracts import Event, Item, Laid, RawAmount, RawHelp, RawLines, RawReading
from andaaz.engine.index import FrameIndex
from andaaz.engine.numbers import count, kitchen, parse_amount, show
from andaaz.engine.reconcile import reconcile
from tests.kitchen import jpeg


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


def test_a_quarter_of_an_hour_is_said_in_minutes():
    assert show(Quantity(source="heard", low=0.25, high=0.25, unit="hr")) == "15 min"
    assert show(Quantity(source="heard", low=1, high=1, unit="hr")) == "1 hr"


@pytest.mark.parametrize("text, low, high, unit", [
    ("ಒಂದು ಐದು ಕೆಜಿ", 5, 5, "kg"), ("ek paanch minute", 5, 5, "min"), ("ek do chammach", 1, 2, "spoon"), ("1-5 kg", 1, 5, "kg")])
def test_one_before_a_number_means_about(text, low, high, unit):
    """From a real recording in Kannada: "ondu aidu kg" became one to five kilos of sugar."""
    q = parse_amount(text)
    assert (q.low, q.high, q.unit) == (low, high, unit)


def test_her_language_is_known_even_when_transcribe_does_not_say():
    words = [Word(i=0, text="ಸಕ್ಕರೆ", start=0, end=1, confidence=1), Word(i=1, text="ok", start=1, end=2, confidence=1)]
    assert guide.language_of(words, ["kn-IN", "en-IN"]) == "kn-IN" and guide.language_of(words[1:], ["kn-IN", "en-IN"]) is None


# --- her way -----------------------------------------------------------------------

def read(text, **more):
    words = [Word(i=n, text=w, start=n, end=n + 0.5, confidence=0.9) for n, w in enumerate(text.split())]
    return align([RawReading.model_validate(more)], words, [], 60, 59.5)


def tip(text, gloss):
    return read(text, tips=[{"first_word": 0, "last_word": 1, "text": gloss}])[1]


def test_a_tip_keeps_her_words_and_cannot_add_a_number():
    [kept] = tip("dheere daalna", "Pour slowly or it splits.")
    assert kept.gloss == "Pour slowly or it splits." and kept.quote == "dheere daalna"
    assert tip("dheere daalna", "Pour for 5 minutes.") == [] and tip("dheere daalna", " ") == []


@pytest.mark.parametrize("heat, kept", [("until hot", None), ("low heat", "low heat"), ("Medium flame", "Medium flame")])
def test_waiting_until_hot_is_not_a_flame(heat, kept):
    """Seen on the real clip."""
    [doing], *_ = read("", steps=[{"title": "Heat", "start": 0, "end": 5, "text": "Heat the pan.", "heat": heat}])
    assert doing.heat == kept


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

def test_only_what_was_never_used_is_left_on_the_counter():
    *_, laid, tools = read("", unused=[{"ingredient": "mawa", "at": 3.2}, {"ingredient": "ghee", "at": 2}], tools=["Deep pan", "deep pan"],
                           steps=[{"title": "Melt", "start": 0, "end": 9, "text": "Melt {1}.", "foods": [{"ingredient": "ghee", "lands_from": 5}]}])
    assert [(x.name, x.frame) for x in laid] == [("khoya", 3.0)] and tools == ["deep pan"]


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


# --- one box --------------------------------------------------------------------------

def ask(tl, asked, at=50, **raw):
    def models():
        assert raw, "the model should not be needed"
        return Fake(assistant.RawReply(**raw))
    return assistant.ask(tl, asked, at, models)


@pytest.mark.parametrize("text", ["sugar was 3 spoons, not 2", "cheeni teen chammach thi", "3 spoons sugar"])
def test_a_spoken_fix_becomes_an_edit_without_a_model(tl, text):
    r = ask(tl, text)
    assert r.kind == "change" and (r.change.low, r.change.unit) == (3, "spoon") and r.text == "sugar: 3 spoons"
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


# --- a look at the video -----------------------------------------------------------------

class Sees:
    """The cheap model asks for a look, the stronger one answers from the picture."""

    def __init__(self, sight, **raw):
        self.raw = assistant.RawReply(kind="look", look_for="dark orange carrots", **raw)
        self.sight, self.times, self.embedded = assistant.RawSight(**sight), None, 0

    def ask(self, role, system, prompt, schema, **kwargs):
        if schema is assistant.RawReply:
            self.prompt = prompt
            return self.raw
        self.times = kwargs["about"]["times"]
        return self.sight

    def embed(self, text):
        self.embedded += 1
        return [0, 1]


def looked(tl, gate, index=None, at=50, **kwargs):
    eyes = assistant.Eyes(lambda t: jpeg(), 119.5, lambda: index)
    return assistant.ask(tl, "what colour should it be?", at, lambda: gate, eyes, **kwargs)


def test_the_box_finds_the_moment_and_shows_it(tl):
    gate = Sees({"seen": True, "text": "Deep orange, almost red.", "frames": [4, 5, 6]})
    r = looked(tl, gate, FrameIndex([float(t) for t in range(120)], [[0.0, 1.0] if t == 70 else [1.0, 0.0] for t in range(120)]))
    assert (r.kind, r.source, r.text) == ("answer", "video", "Deep orange, almost red.") and gate.embedded == 1
    assert 70 in gate.times and r.moments and len(gate.times) <= 9
    assert all(0 <= m.start < m.end <= tl.duration for m in r.moments)


def test_without_an_index_it_looks_where_the_video_is(tl):
    gate = Sees({"seen": True, "text": "Orange.", "frames": [5]})
    looked(tl, gate, at=119)
    assert gate.embedded == 0 and gate.times[-1] == 119.5 and gate.times[0] >= 115


def test_seeing_nothing_claims_nothing(tl):
    for sight in ({"seen": False, "text": "Orange."}, {"seen": True, "text": "Orange.", "frames": [12]}):
        r = looked(tl, Sees(sight))
        assert r.kind == "unclear" and "Orange" not in r.text


def test_a_number_read_off_a_picture_is_not_repeated(tl):
    r = looked(tl, Sees({"seen": True, "text": "She used 2 cups.", "frames": [1]}))
    assert "2" not in r.text and r.moments


def test_a_follow_up_knows_what_came_before(tl):
    gate = Sees({"seen": True, "text": "Orange.", "frames": [1]})
    looked(tl, gate, before="They asked: when does milk go in?")
    assert "when does milk go in" in gate.prompt


# --- her questions, in her language -------------------------------------------------------

def test_questions_reach_her_in_her_own_language(tl):
    asks = tl.questions
    milk = next(q for q in asks if q.kind == "same_or_more")
    lines = [{"id": milk.id, "text": "यह दूध उसी 1 लीटर में से था?"}, {"id": asks[0].id, "text": "What did you add?"},
             {"id": asks[1].id, "text": "क्या 2 किशमिश डाली थी?"}, {"id": "q-made-up", "text": "नमस्ते"}]
    made = guide.in_her_language(asks, "hi-IN", Fake(RawLines(lines=lines)))
    assert list(made) == [milk.id]  # not her script, a number that was never there, and an invented question are dropped
    assert guide.in_her_language(asks, "hi-IN", Fake(RuntimeError())) == {}
    assert guide.in_her_language(asks, None, None) == {}


def test_her_language_is_the_one_she_speaks():
    def words(**n):
        return [Word(i=0, text="x", start=0, end=1, confidence=1, language=code.replace("_", "-")) for code, k in n.items() for _ in range(k)]
    assert guide.language_of(words(en_IN=7, ta_IN=3), ["ta-IN", "en-IN"]) == "ta-IN"
    assert guide.language_of(words(en_IN=9, hi_IN=1), ["hi-IN", "en-IN"]) is None
    assert guide.language_of([], ["bn-IN"]) == "bn-IN" and guide.language_of([], ["en-IN"]) is None


def test_a_question_that_changed_is_not_shown_with_old_words(tl):
    assert all(q.hers for q in build(tl).questions)
    tl.questions[0].prompt = "Something else?"
    assert build(tl).questions[0].hers is None
