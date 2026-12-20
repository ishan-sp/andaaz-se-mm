import random

import pytest

from andaaz.contracts import Quantity, Word
from andaaz.engine import audit, compose, corrections, questions
from andaaz.engine.contracts import Correction, Doing, Event, Mention, RawRecipe, Timeline
from andaaz.engine.reconcile import canonical, reconcile
from andaaz.engine.view import TimelineView

HEARD = Quantity(source="heard", low=2, high=2, unit="tbsp")


def mention(id, t, name="ghee", tense="now", polarity="added", heard=None, kind="ingredient"):
    return Mention(id=id, kind=kind, first_word=0, last_word=0, start=t, end=t + 0.5, quote=f"quote {id}",
                   ingredient=name, tense=tense, polarity=polarity, heard=heard)


def event(id, t, name="ghee", confidence=0.9, kind="add", length=1.0, look=""):
    return Event(id=id, kind=kind, start=t, end=t + length, ingredient=name, confidence=confidence, look=look,
                 frames=[t])


def drafted(plans):
    return RawRecipe(steps=[audit.draft(p) for p in plans])


def groups(items):
    return {(i.name, i.group) for i in items}


# --- reconcile -----------------------------------------------------------------------

def test_words_and_action_at_the_same_time_match():
    [item] = reconcile([mention("m1", 10)], [event("e1", 11)])
    assert (item.group, item.mention_ids, item.event_ids, item.start) == ("matched", ["m1"], ["e1"], 11)


def test_an_afterthought_is_matched_backwards():
    [item] = reconcile([mention("m1", 300, tense="afterthought")], [event("e1", 20)])
    assert item.group == "matched" and item.start == 20


def test_an_afterthought_never_matches_the_future():
    items = reconcile([mention("m1", 20, name="sugar", tense="earlier")], [event("e1", 60, name=None)])
    assert {i.group for i in items} == {"unseen", "silent"}


def test_an_announcement_is_matched_forwards():
    [item] = reconcile([mention("m1", 10, tense="upcoming")], [event("e1", 35)])
    assert item.group == "matched"


def test_a_silent_addition_is_kept():
    assert groups(reconcile([], [event("e1", 5, name="salt")])) == {("salt", "silent")}


def test_something_said_but_not_seen_is_kept():
    assert groups(reconcile([mention("m1", 5, name="saffron")], [])) == {("saffron", "unseen")}


def test_do_not_add_sugar_never_adds_sugar():
    items = reconcile([mention("m1", 5, name="sugar", polarity="not_added")], [])
    assert not any(i.included for i in items)


def test_denied_but_seen_becomes_a_question():
    events = [event("e1", 5, name="sugar")]
    items = reconcile([mention("m1", 30, name="cheeni", polarity="not_added")], events)
    assert "was_it_added" in {q.kind for q in questions.build(items, events)}


def test_hindi_and_english_names_meet():
    assert canonical("doodh") == canonical("Milk") == "milk"
    assert canonical("grated carrots") == canonical("gajar") == "carrot"
    assert canonical("milk powder") != "milk"


def test_unnamed_action_takes_its_name_from_the_words():
    [item] = reconcile([mention("m1", 10, name="cardamom")], [event("e1", 10, name=None)])
    assert item.name == "cardamom"


def test_two_names_do_not_share_one_action():
    items = reconcile([mention("m1", 10, name="milk"), mention("m2", 10.2, name="sugar")], [event("e1", 10, name="milk")])
    assert groups(items) == {("milk", "matched"), ("sugar", "unseen")}


def test_a_close_call_is_marked_not_guessed():
    items = reconcile([mention("m1", 100, tense="earlier")], [event("e1", 70), event("e2", 85)])
    assert any(i.ambiguous_with for i in items)


def test_two_pours_close_together_are_one_addition():
    [item] = reconcile([mention("m1", 10)], [event("e1", 10), event("e2", 15)])
    assert item.event_ids == ["e1", "e2"] and item.end == 16


def test_two_different_spoken_amounts_are_not_picked_between():
    other = Quantity(source="heard", low=5, high=5, unit="tbsp")
    [item] = reconcile([mention("m1", 10, heard=HEARD), mention("m2", 10.5, heard=other)], [event("e1", 10)])
    assert item.quantity.source == "unknown" and item.conflict


# --- audit ---------------------------------------------------------------------------

def plans():
    return [audit.StepPlan(id="s1", start=0, end=5, reference_frame=5, item_ids=["i1"], look_for="Red"),
            audit.StepPlan(id="s2", start=5, end=9, reference_frame=9, time_ids=["m4"])]


def raw(one="Add {item:i1}.", two="Cook for {time:m4}.", look="Turns red"):
    return RawRecipe(steps=[{"id": "s1", "text": one, "look_for": look}, {"id": "s2", "text": two}])


def test_clean_text_passes():
    assert audit.audit(raw(), plans()) == []


@pytest.mark.parametrize("bad", [
    {"one": "Add 2 tbsp {item:i1}."}, {"one": "Add two spoons of {item:i1}."}, {"one": "Add ghee."},
    {"one": "Add {item:i1} and {item:i9}."}, {"two": "Cook for five minutes."}, {"two": "Cook for {time:m9}."},
    {"look": "After 5 minutes"}, {"one": "Add {item:i1} {oops}."}, {"two": "  "},
])
def test_anything_without_evidence_is_caught(bad):
    assert audit.audit(raw(**bad), plans())


@pytest.mark.parametrize("text", ["", "Add {item:i1} and fry.", "Add 3 cups of {item:i1}. Stir.", "Add {item:i1}. Add {item:i1}."])
def test_a_draft_always_passes_the_audit(text):
    """It is what ships when the editor fails, so it may not depend on how well the reader wrote."""
    one, two = plans()
    assert audit.audit(drafted([one.model_copy(update={"draft": text}), two]), plans()) == []


def test_one_bad_number_costs_a_sentence_not_the_recipe(tl):
    tl.steps[0].text = f"{tl.steps[0].text} Wait 9 hours."
    assert "9" not in audit.enforce(tl).steps[0].text


# --- the timeline: random kitchens ----------------------------------------------------

NAMES = ["ghee", "milk", "sugar", "carrot", "cardamom", "doodh", None]
TENSES = ["now", "upcoming", "earlier", "afterthought"]


def kitchen(seed):
    r = random.Random(seed)
    duration = r.uniform(5, 1200)
    words, t = [], 0.0
    while t < duration - 1 and len(words) < 60:
        t += r.uniform(0, duration / 40)
        end = min(t + r.uniform(0.05, 0.8), duration)
        if t < end:
            words.append(Word(i=len(words), text="w", start=t, end=end, confidence=1))
        t = end
    mentions = []
    for n in range(r.randint(0, 12) if words else 0):
        w = r.choice(words)
        kind = r.choice(["ingredient"] * 4 + ["doneness", "duration"])
        mentions.append(Mention(
            id=f"m{n}", kind=kind, first_word=w.i, last_word=w.i, start=w.start, end=w.end, quote="q",
            ingredient=r.choice(NAMES), tense=r.choice(TENSES),
            polarity=r.choice(["added"] * 4 + ["not_added", "optional"]), heard=r.choice([None, None, HEARD])))
    events = []
    for n in range(r.randint(0, 12)):
        a = r.uniform(0, duration)
        events.append(Event(id=f"e{n}", kind=r.choice(["add", "add", "stir", "state_change"]), start=a,
                            end=min(duration, a + r.uniform(0, 8)), ingredient=r.choice(NAMES),
                            confidence=r.random(), frames=[a]))
    spans = []
    if words and r.random() < 0.7:
        marks = sorted(r.sample(range(len(words)), min(len(words), r.randint(1, 5))))
        marks[0] = 0
        for a, b in zip(marks, [*marks[1:], len(words)]):
            inside = (words[a].start, words[b - 1].end)
            foods = [(m.id, None) for m in mentions if m.kind == "ingredient" and a <= m.first_word < b]
            foods += [(None, e.id) for e in events if e.kind == "add" and inside[0] <= e.start < inside[1]]
            spans.append(Doing(title="Cook", text=" ".join(f"Add {{{n}}}." for n in range(1, len(foods) + 1)), start=inside[0],
                               end=inside[1], words=(a, b - 1), film=(a, min(a + 3, b - 1)), foods=foods))
    items = reconcile(mentions, events)
    p = audit.plan_steps(spans, words, mentions, events, items, duration, max(0, int(duration * 2) - 1) / 2)
    return r, Timeline(title="t", duration=duration, mode="full", words=words, mentions=mentions, events=events,
                       items=items, steps=audit.written(drafted(p), p), questions=questions.build(items, events),
                       silences=[(x, x + 0.3) for x in sorted(r.uniform(0, duration - 0.3) for _ in range(5))])


def random_edit(r, tl):
    ids = [i.id for i in tl.items] or ["i0"]
    a, b = sorted(r.uniform(0, tl.duration) for _ in range(2))
    item = r.choice(tl.items) if tl.items else None
    return Correction(op=r.choice(["set_amount", "confirm", "reject", "rename", "retime", "choose_event", "merge", "add"]),
                      item_id=r.choice(ids), name="jaggery", low=1, high=2, unit="cup", start=a, end=b,
                      other_id=r.choice([*(item.ambiguous_with if item else []), *ids]))


@pytest.mark.parametrize("block", range(4))
def test_promises_hold_for_random_kitchens(block):
    for seed in range(block * 500, block * 500 + 500):
        r, tl = kitchen(seed)
        assert audit.problems(audit.enforce(tl)) == [], seed
        assert kitchen(seed)[1] == tl, seed
        history = [tl]
        for _ in range(4):
            try:
                history.append(corrections.apply(history[-1], random_edit(r, history[-1])))
            except corrections.CorrectionError:
                continue
        last = history[-1]
        assert audit.problems(last) == [], seed
        for n, past in enumerate(history):  # every earlier version can be reached again
            again = corrections.as_of(last, n)
            assert (again.items, again.questions) == (past.items, past.questions), seed
        assert corrections.redo(corrections.undo(last)) == last or not last.log, seed

        view = TimelineView(last)
        recipe = view.recipe()
        assert len(recipe.ingredients) == len(view.state_at(last.duration)), seed
        cited = [c for s in recipe.steps for c in s.cue_ids]
        assert not recipe.steps or sorted(cited) == sorted(i.cue_id for i in recipe.ingredients), seed
        assert not any("{" in s.instruction for s in recipe.steps), seed
        for preset in ("full", "compact", "ingredients", "doneness"):
            cuts = view.edit_list(preset).cuts
            assert all(0 <= c.start < c.end <= last.duration for c in cuts), (seed, preset)
            assert all(a.end <= b.start for a, b in zip(cuts, cuts[1:])), (seed, preset)
            edges = [t for c in cuts for t in (c.start, c.end)]
            assert not any(w.start < t < w.end for t in edges for w in last.words), (seed, preset)


# --- view and corrections, one behaviour at a time -------------------------------------

@pytest.fixture
def tl():
    mentions = [mention("m1", 10, heard=HEARD), mention("m2", 30, name="milk")]
    events = [event("e1", 11), event("e2", 31, name="milk"), event("e3", 50, name="sugar"),
              event("e4", 60, name=None, kind="state_change")]
    items = reconcile(mentions, events)
    p = audit.plan_steps([], [], mentions, events, items, 90, 89.5)
    return Timeline(title="Halwa", duration=90, mode="full", mentions=mentions, events=events, items=items,
                    steps=audit.written(drafted(p), p), questions=questions.build(items, events))


def test_moving_through_the_video(tl):
    v = TimelineView(tl)
    assert [i.name for i in v.state_at(40)] == ["ghee", "milk"]
    assert v.next(12).id == "e2" and v.previous(40).id == "e2" and v.next(99) is None
    assert v.next(0, "state_change").id == "e4"
    assert v.find("doodh")[0].start == 31 and v.find("paneer") == []
    assert v.at(11.5).event_ids == ["e1"] and v.at(-5).t == 0 and v.at(999).t == 90


def test_evidence_says_why(tl):
    e = TimelineView(tl).evidence("i1")
    assert e.quotes == ["quote m1"] and e.frames == [11] and "in her words" in e.why


def test_answers_change_the_text_and_can_be_undone(tl):
    milk = TimelineView(tl).find("milk")[0].id
    new = corrections.apply(tl, Correction(op="set_amount", item_id=milk, low=1, high=2, unit="litre"))
    text = " ".join(s.instruction for s in TimelineView(new).recipe().steps)
    assert "1–2 litre milk" in text and "2 tbsp ghee" in text
    assert f"q-{milk}-amount" not in {q.id for q in new.questions}
    assert corrections.undo(new).items == tl.items


def test_a_rejected_item_leaves_the_recipe_and_its_step(tl):
    sugar = TimelineView(tl).find("sugar")[0].id
    recipe = TimelineView(corrections.apply(tl, Correction(op="reject", item_id=sugar))).recipe()
    assert "sugar" not in str(recipe.model_dump())


def test_bad_edits_are_refused(tl):
    for c in (Correction(op="reject", item_id="i99"), Correction(op="set_amount", item_id="i1", low=3, high=1, unit="g"),
              Correction(op="add", name="salt", start=10, end=500), Correction(op="merge", item_id="i1", other_id="i1"),
              Correction(op="choose_event", item_id="i1", other_id="e3")):
        with pytest.raises(corrections.CorrectionError):
            corrections.apply(tl, c)


def test_a_forged_amount_is_removed_before_publishing(tl):
    tl.items[1].quantity = Quantity(source="seen", low=1, high=1, unit="cup")
    assert audit.enforce(tl).items[1].quantity.source == "unknown"


def test_a_habit_needs_two_answers_in_the_same_unit():
    s = [{"low": 1, "high": 2, "unit": "tbsp"}]
    assert corrections.usual(s) is None and corrections.usual([]) is None
    assert corrections.usual([*s, {"low": 2, "high": 3, "unit": "tbsp"}]).low == 1.5
    assert corrections.usual([*s, {"low": 1, "high": 1, "unit": "cup"}]) is None
    assert corrections.habit_key("थोड़ा सा", "Ghee") == "CAL#थोड़ा-सा#ghee"


def test_the_short_film_keeps_every_step_of_a_long_recipe():
    """It used to fill up from the front, so the seasoning and the serving were never shown."""
    words = [Word(i=n, text="w." if n % 10 == 9 else "w", start=n, end=n + 0.9, confidence=1) for n in range(400)]
    doings = [Doing(title=f"Step {n}", text="Stir.", start=n * 40, end=n * 40 + 40, words=(n * 40, n * 40 + 39),
                    film=(n * 40, n * 40 + 19)) for n in range(10)]
    p = audit.plan_steps(doings, words, [], [], [], 400, 399.5)
    film = TimelineView(Timeline(title="t", duration=400, mode="full", words=words, steps=audit.written(drafted(p), p))).edit_list()
    assert {c.caption for c in film.cuts} == {f"Step {n}" for n in range(10)} and film.seconds <= 121
    assert all(words[int(c.end - 0.5)].text.endswith(".") for c in film.cuts)


# --- she puts herself right ----------------------------------------------------------------

def _said(n, t, name, tense="now", **extra):
    return Mention(id=f"m{n}", kind="ingredient", first_word=n, last_word=n, start=t, end=t + 1, quote=name,
                   ingredient=name, tense=tense, **extra)


def _seen(n, t, name, confidence=0.95):
    return Event(id=f"e{n}", kind="add", start=t, end=t + 2, ingredient=name, confidence=confidence)


@pytest.mark.parametrize("seen", ["yogurt", "milk"])
def test_milk_that_was_really_curd_is_one_ingredient(seen):
    said = [_said(1, 10, "milk"), _said(2, 60, "milk", "afterthought", polarity="not_added"),
            _said(3, 61, "curd", "afterthought", takes_back="milk")]
    items = reconcile(said, [_seen(1, 10, seen)])
    assert [(i.name, i.start, i.included) for i in items] == [("yogurt", 10, True)]
    assert items[0].conflict == "She said milk, then corrected it to yogurt."


def test_words_she_took_back_do_not_claim_another_moment():
    """There is an unnamed pour nearby, and it is not the cardamom."""
    said = [_said(1, 10, "cinnamon"), _said(2, 14, "cardamom", takes_back="cinnamon")]
    items = reconcile(said, [_seen(1, 9, None), _seen(2, 14, "cardamom").model_copy(update={"mention_id": "m2"})])
    assert [(i.name, i.start, i.mention_ids) for i in items] == [(None, 9, []), ("cardamom", 14, ["m1", "m2"])]


def test_a_slip_does_not_lend_its_amount_to_the_right_food():
    litre = Quantity(source="heard", low=1, high=1, unit="litre")
    item, = reconcile([_said(1, 10, "milk", heard=litre), _said(2, 60, "curd", takes_back="milk")], [_seen(1, 10, "yogurt")])
    assert item.name == "yogurt" and item.quantity.source == "unknown"


def test_a_corrected_amount_wins_without_a_question():
    two, three = (Quantity(source="heard", low=n, high=n, unit="tbsp") for n in (2, 3))
    item, = reconcile([_said(1, 10, "ghee", heard=two), _said(2, 14, "ghee", takes_back="ghee", heard=three)],
                      [_seen(1, 11, "ghee")])
    assert item.quantity == three and not item.heard_options and "then corrected it to 3 tbsp" in item.conflict


def test_what_she_forgot_to_say_joins_the_moment_it_went_in():
    items = reconcile([_said(1, 10, "carrot"), _said(2, 80, "milk", "afterthought")],
                      [_seen(1, 10, "carrot"), _seen(2, 30, "milk")])
    assert [(i.name, i.start, i.group) for i in items] == [("carrot", 10, "matched"), ("milk", 30, "matched")]


def test_saying_milk_while_pouring_curd_is_pointed_out():
    item, = reconcile([_said(1, 10, "milk")], [_seen(1, 10, "yogurt")])
    assert item.conflict == "She said milk. In the video it looks more like yogurt."


# --- amounts worth checking with her -------------------------------------------------------

def heard(low, unit, high=None):
    return Quantity(source="heard", low=low, high=high or low, unit=unit)


def doubtful(quantity, typical, name="salt", others=()):
    """One item after the writer gave its own idea of the usual amount."""
    items = reconcile([mention("m1", 10, name=name, heard=quantity), *others], [])
    raw = RawRecipe(steps=[], typical=[{"item_id": i.id, "low": typical[0], "high": typical[1], "unit": typical[2]}
                                       for i in items if i.name == name])
    compose.typical(raw, items)
    return items


def test_a_clear_word_that_cannot_be_right_is_asked_about():
    [salt] = doubtful(heard(1, "cup"), (1, 2, "tsp"))
    assert salt.doubt == "unusual" and salt.quantity == heard(1, "cup")  # her words are never changed
    [q] = questions.build([salt], [])
    assert q.kind == "which_amount" and q.amounts == [salt.quantity] and "1 cup of salt is a lot" in q.prompt


@pytest.mark.parametrize("said,usual", [
    ((1, "tbsp"), (1, 2, "tsp")), ((1, "kg"), (500, 750, "g")), ((1, "cup"), (1, 2, "piece")), ((0.1, "tsp"), (1, 2, "tsp"))])
def test_a_generous_small_or_incomparable_amount_is_left_alone(said, usual):
    assert doubtful(heard(*said), usual)[0].doubt is None


def test_cooking_for_a_crowd_is_not_a_mistake():
    items = reconcile([mention("m1", 10, name="salt", heard=heard(1, "cup")), mention("m2", 30, name="sugar", heard=heard(5, "kg"))], [])
    raw = RawRecipe(steps=[], typical=[{"item_id": i.id, "low": 1, "high": 2, "unit": "tsp" if i.name == "salt" else "cup"}
                                       for i in items])
    compose.typical(raw, items)
    assert [i.doubt for i in items] == [None, None]


def test_a_garbled_number_is_kept_and_asked_about_until_she_settles_it():
    m = mention("m1", 10, heard=HEARD)
    m.unclear = True
    items = reconcile([m], [])
    asks = questions.build(items, [])
    assert items[0].quantity == HEARD and items[0].doubt == "unclear" and "unclear here" in asks[0].prompt
    tl = Timeline(title="t", duration=60, mode="speech_only", mentions=[m], items=items, questions=asks)
    fixed = corrections.apply(tl, Correction(op="set_amount", item_id=items[0].id, low=3, high=3, unit="tbsp"))
    assert fixed.items[0].doubt is None and not [q for q in fixed.questions if q.kind == "which_amount"]


def test_a_number_that_is_hard_to_hear_but_just_as_expected_is_not_asked_about():
    m = mention("m1", 10, heard=HEARD)
    m.unclear = True
    for usual, doubt in ((2, None), (30, "unclear")):
        [item] = reconcile([m], [])
        compose.typical(RawRecipe(steps=[], typical=[{"item_id": item.id, "low": usual / 2, "high": usual, "unit": HEARD.unit}]), [item])
        assert item.doubt == doubt


def test_saying_it_twice_clearly_once_is_enough():
    a, b = mention("m1", 10, heard=HEARD), mention("m2", 14, heard=HEARD)
    a.unclear = True
    assert all(i.doubt is None for i in reconcile([a, b], []))


@pytest.mark.parametrize("a,b,same", [("Cashew nuts", "cashew", True), ("desi ghee", "ghee", True), ("green cardamom pods", "elaichi", True),
                                      ("full-fat milk", "doodh", True), ("milk powder", "milk", False), ("black cardamom", "cardamom", False),
                                      ("coconut milk", "milk", False)])
def test_two_names_for_one_food(a, b, same):
    assert (canonical(a) == canonical(b)) is same


@pytest.mark.parametrize("said,plain", [
    ("ghee (clarified butter)", "ghee"), ("white liquid (milk) poured from a bowl into the pan", "milk"), ("ghee or oil", "ghee"),
    ("condensed milk or khoya", "condensed milk"), ("khoya (dried milk solids)", "khoya"), ("ginger in ghee", "ginger"),
    ("white liquid", None), ("yellow powder", None), ("milk powder", "milk powder"), ("chilli powder", "chilli powder"),
    ("soya chunks", "soya chunk"), ("", None), (None, None)])
def test_a_description_is_not_a_name(said, plain):
    """The first four are what real models answered."""
    assert canonical(said) == plain
