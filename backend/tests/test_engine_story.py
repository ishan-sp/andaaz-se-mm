import json
from pathlib import Path

import pytest

from andaaz import sample
from andaaz.contracts import Quantity, Recipe
from andaaz.engine import corrections, questions, story
from andaaz.engine.contracts import Correction
from andaaz.engine.reconcile import reconcile
from andaaz.engine.view import TimelineView
from tests.test_engine_core import HEARD, event, kitchen, mention, random_edit


def q(low, unit, high=None, source="heard"):
    return Quantity(source=source, low=low, high=high or low, unit=unit)


# --- what a person says naturally -----------------------------------------------------------

def test_two_then_no_three_offers_both_numbers():
    items = reconcile([mention("m1", 10, heard=HEARD), mention("m2", 13, heard=q(3, "tbsp"))], [event("e1", 12)])
    [ask] = questions.build(items, [])
    assert ask.kind == "which_amount" and [a.low for a in ask.amounts] == [2, 3]


def test_a_recap_does_not_wipe_out_the_amount_at_the_pour():
    [item] = reconcile([mention("m1", 10, heard=HEARD), mention("m2", 300, tense="earlier", heard=q(4, "tbsp"))],
                       [event("e1", 11)])
    assert item.quantity == HEARD and "4 tbsp at another point" in item.conflict and not questions.build([item], [])


@pytest.mark.parametrize("t,tense", [(1, "now"), (500, "earlier")])
def test_a_list_at_the_start_or_end_fills_the_amount_and_is_not_another_pour(t, tense):
    items = reconcile([mention("m1", t, tense=tense, heard=HEARD), mention("m2", 200)], [event("e1", 201)])
    assert [(i.group, i.quantity) for i in items] == [("matched", HEARD)]


def test_one_litre_poured_in_two_parts():
    events = [event("e1", 11, "milk"), event("e2", 130, "milk")]
    tl = sample.timeline().model_copy(update={
        "duration": 200, "words": [], "mentions": [mention("m1", 10, "milk", heard=q(1, "litre"))], "events": events,
        "steps": [], "items": reconcile([mention("m1", 10, "milk", heard=q(1, "litre"))], events)})
    tl.questions = questions.build(tl.items, events)
    [ask] = tl.questions
    assert ask.kind == "same_or_more"
    one = corrections.apply(tl, corrections.answer(tl, ask.id, "part"))
    [line] = story.build(one).ingredients
    assert line.total.amounts[0].low == 1 and line.total.unknown == 0 and not one.questions
    assert len(story.build(one).additions[0].moments) == 2
    two = corrections.apply(tl, corrections.answer(tl, ask.id, "extra"))
    assert [x.kind for x in two.questions] == ["amount"] and story.build(two).ingredients[0].total.unknown == 1


def test_totals_add_only_what_can_be_added():
    t = story.total([q(2, "tbsp"), q(3, "tsp"), q(1, "cup"), Quantity(source="unknown")])
    assert [(a.low, a.unit) for a in t.amounts] == [(3, "tbsp"), (1, "cup")] and t.unknown == 1
    alone = Quantity(source="seen", low=0.75, high=1, unit="tbsp")  # one helping reads the same in the list and in its step
    assert story.total([alone]).amounts[0].model_dump() == {"low": 0.75, "high": 1, "unit": "tbsp"}
    assert story.total([q(600, "g"), q(0.5, "kg")]).amounts[0].model_dump() == {"low": 1.1, "high": 1.1, "unit": "kg"}


# --- every answer and edit ------------------------------------------------------------------

@pytest.fixture
def tl():
    return sample.timeline()


def ask(tl, kind):
    return next(x for x in tl.questions if x.kind == kind)


def test_the_sample_has_every_ambiguity(tl):
    s = story.build(tl)
    assert {x.kind for x in s.questions} >= {"amount", "which_amount", "same_or_more", "was_it_added", "what_was_this"}
    assert "salt" in {x.name for x in s.left_out} and "salt" not in {x.name for x in s.additions}
    ghee = next(i for i in s.ingredients if i.name == "ghee")
    assert (ghee.total.amounts[0].low, len(ghee.additions)) == (3, 2)
    assert s.steps[1].timers[0].seconds == 300 and any(c.kind == "gap" for c in s.chapters)
    assert "doodh" in next(a for a in s.additions if a.name == "milk").search


@pytest.mark.parametrize("kind,reply,op", [
    ("which_amount", {"low": 0.75, "unit": "cup"}, "set_amount"), ("amount", {"low": 1, "high": 2, "unit": "pinch"}, "set_amount"),
    ("was_it_added", {"choice": "Yes"}, "confirm"), ("was_it_added", {"choice": "No"}, "reject"),
    ("what_was_this", {"choice": "khoya"}, "rename"), ("what_was_this", {"choice": "nothing"}, "reject"),
    ("same_or_more", {"choice": "extra"}, "separate")])
def test_each_answer_settles_its_question(tl, kind, reply, op):
    question = ask(tl, kind)
    edit = corrections.answer(tl, question.id, **reply)
    new = corrections.apply(tl, edit)
    assert edit.op == op and question.id not in {x.id for x in new.questions}
    assert corrections.undo(new).questions == tl.questions
    with pytest.raises(corrections.CorrectionError, match="already settled"):
        corrections.answer(new, question.id, **reply)


def test_nonsense_answers_are_refused(tl):
    for kind, reply in (("was_it_added", {"choice": "maybe"}), ("amount", {"choice": "lots"}), ("which_amount", {})):
        with pytest.raises(corrections.CorrectionError):
            corrections.answer(tl, ask(tl, kind).id, **reply)


def test_history_reads_like_a_person_wrote_it(tl):
    new = corrections.apply(tl, Correction(op="rename", item_id=ask(tl, "what_was_this").item_id, name="khoya"))
    new = corrections.apply(new, Correction(op="set_amount", item_id=ask(tl, "what_was_this").item_id, low=1, high=1, unit="cup"))
    h = story.build(corrections.undo(new)).history
    assert [e.text for e in h.entries] == ["something is khoya", "khoya: 1 cup"]
    assert (h.applied, h.can_undo, h.can_redo) == (1, True, True)


def test_moving_an_addition_by_hand_moves_its_clip(tl):
    item = next(i for i in tl.items if i.name == "sugar")
    new = corrections.apply(tl, Correction(op="retime", item_id=item.id, start=90, end=92))
    assert TimelineView(new).moments(next(i for i in new.items if i.id == item.id)) == [(90, 92)]


def test_her_measure_is_shown_in_millilitres_only_if_she_saved_it(tl):
    tl.items[0].quantity = q(2, "katori")
    assert story.build(tl).additions[0].millilitres is None
    assert story.build(tl, {"katori": 150}).additions[0].millilitres.low == 300


# --- the short film -------------------------------------------------------------------------

def test_the_film_is_short_and_keeps_both_ends_of_a_long_pour(tl):
    film = story.build(tl).films["short"]
    assert film.seconds <= 72 and film.left_out == 0 and len(film.cuts) > 4
    carrot = [c for c in film.cuts if "carrot" in c.caption]
    assert carrot[0].start <= 21 and carrot[-1].end >= 29


def test_a_corrected_amount_reaches_the_film(tl):
    sugar = ask(tl, "which_amount")
    new = corrections.apply(tl, corrections.answer(tl, sugar.id, low=0.75, unit="cup"))
    assert any("¾ cup sugar" in c.caption for c in story.build(new).films["additions"].cuts)


# --- the document itself --------------------------------------------------------------------

@pytest.mark.parametrize("block", range(2))
def test_every_document_is_consistent(block):
    for seed in range(block * 250, block * 250 + 250):
        r, tl = kitchen(seed)
        for _ in range(3):
            try:
                tl = corrections.apply(tl, random_edit(r, tl))
            except corrections.CorrectionError:
                continue
        s = story.build(tl)
        ids = {a.id for a in s.additions}
        listed = [x for i in s.ingredients for x in i.additions]
        assert set(listed) <= ids and len(listed) == len(set(listed)), seed
        assert {p.addition for step in s.steps for p in step.pieces if p.addition} <= ids, seed
        assert {c.addition for c in s.chapters if c.addition} | {x.addition for x in s.questions} <= ids, seed
        assert all((a.amount is None) == (a.source == "unknown") for a in s.additions), seed
        assert all("".join(p.text for p in step.pieces) == step.text for step in s.steps), seed
        assert all(0 <= c.start <= c.end <= tl.duration for c in s.chapters), seed
        assert all((a.status == "ask") == (a.id in {x.addition for x in s.questions}) for a in s.additions), seed
        longest = max((c.end - c.start for c in s.films["short"].cuts), default=0)
        assert s.films["short"].seconds <= max(90, tl.duration / 2, longest) + 0.01, seed
        assert story.Story.model_validate_json(s.model_dump_json()) == s, seed


def test_without_the_timeline_the_recipe_is_still_readable():
    s = story.from_recipe(Recipe(title="Halwa", ingredients=[{"name": "ghee", "quantity": q(2, "tbsp")}],
                                 steps=[{"id": "s1", "instruction": "Add ghee.", "start": 0, "end": 5}]), "Expired.")
    assert s.read_only == "Expired." and s.ingredients[0].total.amounts[0].low == 2 and s.steps[0].text == "Add ghee."


def test_the_web_sample_is_up_to_date():
    """If this fails, run: python -m andaaz.sample ../web/src/lib/fixture.json"""
    saved = Path(__file__).parents[2] / "web/src/lib/fixture.json"
    assert json.loads(saved.read_text(encoding="utf-8")) == json.loads(sample.story().model_dump_json())
