import json
from types import SimpleNamespace

import pytest

from andaaz.contracts import Quantity, Word
from andaaz.engine import audit, llm, questions, signals, stages
from andaaz.engine.annotate import annotate, contiguous
from andaaz.engine.contracts import Event, Item, Mention, RawAmount, Rejected, StepSpan
from andaaz.engine.index import FrameIndex
from andaaz.engine.investigate import investigate
from andaaz.engine.measure import accept
from andaaz.engine.observe import merge
from andaaz.engine.reconcile import reconcile
from andaaz.engine.sheets import contact_sheet
from andaaz.engine.view import TimelineView
from andaaz.transcript import parse_words
from tests.kitchen import RID, SUB, FakeModels, jpeg, kitchen, transcript

WORDS = [("ab", 4), ("thoda", 4.5), ("sa", 5), ("ghee", 5.5), ("daalo", 6), ("do", 12), ("chammach", 12.5),
         ("cheeni", 13), ("paanch", 15), ("minute", 15.5)]


def speech(prompt, tools):
    return {"steps": [{"id": "a", "first_word": 0, "last_word": 4}, {"id": "b", "first_word": 5, "last_word": 9}],
            "mentions": [
                {"kind": "ingredient", "first_word": 1, "last_word": 3, "ingredient": "ghee"},
                {"kind": "ingredient", "first_word": 5, "last_word": 7, "ingredient": "sugar", "amount_first": 5,
                 "amount_last": 6, "claimed_low": 9, "claimed_high": 9, "claimed_unit": "cup"},
                {"kind": "duration", "first_word": 8, "last_word": 9, "amount_first": 8, "amount_last": 9},
                {"kind": "ingredient", "first_word": 90, "last_word": 99, "ingredient": "nonsense"}]}


def sees_ghee(prompt, tools):  # every sheet shows ghee going in at tiles 5 to 7
    return {"hits": [{"first_tile": 5, "last_tile": 7, "kind": "add", "ingredient": "ghee", "look": "golden",
                      "confidence": 0.9}]}


def nothing(prompt, tools):
    return {"hits": []}


def amount(prompt, tools):
    return {"visible": True, "low": 1, "high": 2, "unit": "tbsp", "scale_reference": "steel spoon", "confidence": 0.8}


def writer(prompt, tools):
    plan = json.loads(prompt.split("DATA\n")[1].split("\nFix these")[0])["plan"]
    return {"steps": [{"id": p["id"], "text": " ".join([f"Add {{item:{i}}} gently." for i in p["items"]]
                                                       + [f"Wait {{time:{t}}}." for t in p["times"]]) or "Stir well."}
                      for p in plan]}


def cannot_tell(prompt, tools):
    return {"verdict": "cannot_tell", "confidence": 0.1}


def run(models, **world):
    event, s3 = kitchen(**world)
    ctx = stages.Run(stages.Files(s3, "b", event), event, models=models)
    return stages.run_all(ctx), ctx, s3


GOOD = dict(speech=speech, sheet=sees_ghee, finding=cannot_tell, amount=amount, recipe=writer)


# --- whole runs, one per mode in the plan ------------------------------------------------

def test_a_normal_video():
    tl, *_ = run(FakeModels(**GOOD), words=WORDS)
    recipe = TimelineView(tl).recipe()
    amounts = {i.name: i.quantity for i in recipe.ingredients}
    assert tl.mode == "full" and not tl.coverage.partial and audit.problems(tl) == []
    assert amounts["ghee"] == Quantity(source="seen", low=1, high=2, unit="tbsp")
    # Her words, not the model's claim of nine cups.
    assert amounts["sugar"] == Quantity(source="heard", low=2, high=2, unit="spoon")
    text = " ".join(s.instruction for s in recipe.steps)
    assert "1–2 tbsp ghee" in text and "2 spoon sugar" in text and "5 min" in text


@pytest.mark.parametrize("audio", [True, False])
def test_nobody_speaks(audio):
    tl, *_ = run(FakeModels(**{**GOOD, "speech": None}), audio=audio)
    assert tl.mode == "visual_only" and TimelineView(tl).recipe().ingredients[0].name == "ghee"
    assert TimelineView(tl).recipe().steps


def test_nothing_visible_falls_back_to_the_words():
    tl, *_ = run(FakeModels(**{**GOOD, "sheet": nothing}), words=WORDS)
    assert tl.mode == "speech_only" and {i.name for i in tl.items} == {"ghee", "sugar"}
    assert [q.item_id for q in tl.questions if q.kind == "amount"]


def test_a_dark_video_is_not_sent_to_the_model():
    models = FakeModels(**GOOD)
    tl, *_ = run(models, words=WORDS, shade=2)
    assert "RawSheet" not in models.asked and tl.mode == "speech_only"
    assert tl.coverage.partial and tl.coverage.gaps[0].reason == "Too dark to see."


def test_the_vision_model_is_down():
    tl, *_ = run(FakeModels(**{**GOOD, "sheet": None}), words=WORDS)
    assert tl.mode == "speech_only" and any("speech alone" in n for n in tl.coverage.notes)


def test_the_speech_model_is_down():
    tl, *_ = run(FakeModels(**{**GOOD, "speech": None}), words=WORDS)
    assert tl.mode == "visual_only" and any("video alone" in n for n in tl.coverage.notes)


def test_everything_after_seeing_is_down():
    tl, *_ = run(FakeModels(speech=speech, sheet=sees_ghee), words=WORDS)
    recipe = TimelineView(tl).recipe()
    assert any("plain form" in n for n in tl.coverage.notes) and "Add ghee." in recipe.steps[0].instruction
    assert recipe.questions and audit.problems(tl) == []


def test_both_halves_down_is_a_failure_not_an_empty_recipe():
    with pytest.raises(RuntimeError):
        run(FakeModels(), words=WORDS)


def test_a_video_without_cooking_is_turned_down_in_plain_words():
    with pytest.raises(Rejected, match="couldn't find any cooking"):
        run(FakeModels(**{**GOOD, "speech": lambda *a: {"steps": [], "mentions": []}, "sheet": nothing}), words=WORDS)


# --- money, time, retries ------------------------------------------------------------------

def test_a_retry_pays_only_for_what_is_missing():
    models = FakeModels(**GOOD)
    first, ctx, s3 = run(models, words=WORDS)
    done = len(models.asked)
    assert stages.run_all(ctx) == first and len(models.asked) == done
    del s3.files[f"{ctx.files.base}/{ctx.files.run}/compose.json"]
    stages.run_all(ctx)
    assert models.asked[done:] == ["RawRecipe", "RawHelp"]


def test_a_new_upload_or_language_does_not_reuse_old_results():
    event, s3 = kitchen()
    other = {**event, "prepared": {**event["prepared"], "source": "new-2"}}
    third = {**event, "languages": ["ta-IN"]}
    assert len({stages.Files(s3, "b", e).run for e in (event, other, third)}) == 3


def test_the_budget_refuses_before_spending():
    b = llm.Budget(0.10)
    b.hold(0.08)
    with pytest.raises(llm.OutOfBudget):
        b.hold(0.03)
    b.settle(0.08, 0.01)
    b.hold(0.03)
    assert b.spent == 0.01
    assert sum(stages.CAPS.values()) <= 2.50


def test_no_call_starts_without_time_to_finish():
    with pytest.raises(llm.OutOfTime):
        llm.Models(1, lambda: 30).ask("fast", "", "", RawAmount)


# --- hostile or silly model output --------------------------------------------------------

def test_a_writer_that_invents_amounts_is_replaced_by_code():
    def liar(prompt, tools):
        good = writer(prompt, tools)
        good["steps"][0]["text"] += " Then add 3 cups of water."
        return good

    models = FakeModels(**{**GOOD, "recipe": liar})
    tl, *_ = run(models, words=WORDS)
    assert models.asked.count("RawRecipe") == 3
    assert "water" not in TimelineView(tl).recipe().model_dump_json()


def test_tiles_that_do_not_exist_are_ignored():
    tl, *_ = run(FakeModels(**{**GOOD, "sheet": lambda *a: {"hits": [
        {"first_tile": 9, "last_tile": 9, "kind": "add", "ingredient": "gold", "confidence": 1}]}}), words=WORDS,
        seconds=3)
    assert "gold" not in {i.name for i in tl.items}


@pytest.mark.parametrize("change", [
    {"visible": False}, {"confidence": 0.5}, {"scale_reference": None}, {"unit": "minutes"}, {"unit": "blorps"},
    {"low": 3, "high": 1}, {"low": 1, "high": 50}, {"low": 0, "high": 0}, {"low": None}])
def test_weak_estimates_become_unknown(change):
    assert accept(RawAmount(**{**amount(None, None), **change}), {}).source == "unknown"


def test_estimates_are_ranges_and_know_her_measures():
    q = accept(RawAmount(**{**amount(None, None), "low": 2, "high": 2, "unit": "Steel Katori"}), {"steel katori": 150})
    assert (q.low, q.high, q.unit) == (1.6, 2.5, "steel katori")


def test_a_step_is_not_pictured_by_the_next_one():
    """From the second real run: the ghee step ran on until the pan was full of carrot."""
    words = parse_words(json.loads(transcript(("ghee", 0), ("gajar", 10))))
    spans = [StepSpan(id="a", first_word=0, last_word=0), StepSpan(id="b", first_word=1, last_word=1)]
    change = Event(id="e1", kind="state_change", start=9, end=16, confidence=0.9)
    first, second = audit.plan_steps(spans, words, [], [change], [], 20, 19.5)
    assert first.end == first.reference_frame == 10 and second.start == 10


# --- the investigator ------------------------------------------------------------------------

def case(finding, items, events=()):
    models = FakeModels(finding=finding)
    return investigate(items, [], [], list(events), lambda t: jpeg(), 30, FrameIndex([4.0], [[1, 0, 0.5]]), models)


UNSEEN = Item(id="i1", group="unseen", name="ghee", start=20, end=21)
BLANK = Item(id="i2", group="silent", name=None, start=5, end=6, event_ids=["e1"], confidence=0.7)
E1 = Event(id="e1", kind="add", start=5, end=6, confidence=0.7, frames=[5.0])


def looks(a, b, **answer):
    def solve(prompt, tools):
        assert "4.0s" in tools["search_frames"](query="ghee")
        if b > a:
            tools["look_at_frames"](from_s=a, to_s=b)
        return {"verdict": "found", "start": 5, "end": 6, "confidence": 0.9, **answer}
    return solve


def test_it_finds_what_was_said_but_missed():
    [item], events, _ = case(looks(4, 8), [UNSEEN])
    assert item.group == "matched" and item.start == 5 and events[0].detectors == ["investigator"]


def test_it_joins_an_unnamed_addition_instead_of_counting_it_twice():
    items, events, _ = case(looks(4, 8), [UNSEEN, BLANK], [E1])
    assert len(items) == 1 and items[0].event_ids == ["e1"] and len(events) == 1


@pytest.mark.parametrize("finding", [looks(0, 0), looks(10, 12), looks(4, 8, confidence=0.4)])
def test_a_claim_about_frames_it_never_saw_is_ignored(finding):
    [item], events, _ = case(finding, [UNSEEN])
    assert item.group == "unseen" and not events


def test_an_unnamed_addition_gets_its_name():
    [item], *_ = case(looks(4, 8, ingredient="cardamom"), [BLANK], [E1])
    assert item.name == "cardamom" and item.included


def test_carrot_mistaken_for_meat_is_put_right():
    """From the first real run: the fast model saw raw meat in a halwa, twice, with 0.98 confidence."""
    meat = Item(id="i2", group="silent", name="meat", start=5, end=6, event_ids=["e1"], confidence=0.98)
    event = E1.model_copy(update={"ingredient": "meat"})
    items, events, _ = case(looks(4, 8, ingredient="grated carrot"),
                            [UNSEEN.model_copy(update={"name": "carrot"}), meat], [event])
    assert [(i.name, i.group, i.event_ids) for i in items] == [("carrot", "matched", ["e1"])]
    assert events[0].ingredient == "carrot"


@pytest.mark.parametrize("answer,included", [("milk", True), ("white bowl", False), (None, False)])
def test_an_unspoken_addition_needs_two_independent_answers(answer, included):
    """From the first cloud run: an emptied white bowl became milk, because the question suggested milk."""
    asked = []

    def solve(prompt, tools):
        asked.append(prompt + tools["list_events"](from_s=0, to_s=20))
        return looks(4, 8, ingredient=answer)(prompt, tools)

    milk = BLANK.model_copy(update={"name": "milk", "confidence": 0.85})
    event = E1.model_copy(update={"ingredient": "milk"})
    spoken = Mention(id="m1", kind="doneness", first_word=0, last_word=0, start=0, end=1, quote="x")
    items, *_ = investigate([milk], [], [spoken], [event], lambda t: jpeg(), 30, FrameIndex([4.0], [[1, 0, 0.5]]),
                            FakeModels(finding=solve))
    assert "milk" not in asked[0] and items[0].included is included


def test_a_glimpse_of_the_bowls_does_not_move_the_real_addition():
    """From the first cloud run: pointing at the ghee at 0 s hid the spoonful at 8 s."""
    glimpse = Event(id="e1", kind="add", start=0, end=0.5, ingredient="ghee", confidence=0.85)
    real = Event(id="e2", kind="add", start=8, end=8.5, ingredient="ghee", confidence=0.98)
    said = Mention(id="m1", kind="ingredient", first_word=0, last_word=0, start=8.3, end=8.5, quote="ghee",
                   ingredient="ghee", tense="upcoming")
    [item] = reconcile([said], [glimpse, real])
    assert item.start == 8 and item.event_ids == ["e2", "e1"]


def test_pointing_at_bowls_is_not_an_addition():
    def deny(prompt, tools):
        tools["look_at_frames"](from_s=4, to_s=8)
        return {"verdict": "not_found", "confidence": 0.9}

    assert case(deny, [BLANK.model_copy(update={"name": "water"})], [E1])[:2] == ([], [])


def test_an_unspoken_addition_nobody_checked_is_asked_about():
    [item], *_ = case(cannot_tell, [BLANK.model_copy(update={"name": "water", "confidence": 0.98})], [E1])
    assert item.confidence == 0.7
    assert "was_it_added" in {q.kind for q in questions.build([item], [E1])}


def test_the_agent_is_cut_off_after_five_tool_calls():
    replies = []

    def greedy(prompt, tools):
        replies.extend(tools["list_events"](from_s=0, to_s=9) for _ in range(7))
        return cannot_tell(prompt, tools)

    case(greedy, [UNSEEN])
    assert [r for r in replies].count("No more looks. Answer now.") == 2


# --- smaller parts ----------------------------------------------------------------------------

def test_long_speech_is_read_in_blocks_and_one_bad_block_is_a_gap():
    words = parse_words(json.loads(transcript(*[("w", n * 0.6) for n in range(1200)])))
    seen, broken = [], (500, 750)

    def block(prompt, tools):
        first = int(prompt.split("|")[0])
        seen.append(first)
        if first in broken:
            raise RuntimeError
        return {"steps": [{"id": "x", "first_word": first, "last_word": first + 5}],
                "mentions": [{"kind": "ingredient", "first_word": w, "last_word": w, "ingredient": "milk"}
                             for w in (first + 1, first + 550) if w < 1200]}

    steps, mentions, gaps = annotate(words, 720, FakeModels(speech=block))
    assert sorted(seen) == [0, 500, 500, 750, 1000]  # the block that failed was tried again, in halves
    assert [m.first_word for m in mentions] == [1, 1001]  # words 500+ belong to the block that failed
    assert len(gaps) == 2 and (steps[0].first_word, steps[-1].last_word) == (0, 1199)


def test_steps_cover_every_word_once():
    spans = contiguous([StepSpan(id="b", first_word=6, last_word=7), StepSpan(id="a", first_word=2, last_word=3)], 10)
    assert [(s.first_word, s.last_word) for s in spans] == [(0, 5), (6, 9)] and contiguous([], 10) == []


def test_two_looks_at_one_moment_are_one_event():
    a = Event(id="", kind="add", start=5, end=6, ingredient="milk", confidence=0.6, detectors=["sweep"])
    b = Event(id="", kind="add", start=6.5, end=7, ingredient=None, confidence=0.7, detectors=["closeup"])
    c = Event(id="", kind="add", start=6.5, end=7, ingredient="carrot", confidence=0.7, detectors=["closeup"])
    [one] = merge([a, b])
    assert (one.start, one.end, one.ingredient) == (5, 7, "milk") and one.confidence == pytest.approx(0.8)
    assert len(merge([a, c])) == 2


def test_frame_search_spreads_out_and_survives_saving():
    ix = FrameIndex([0.0, 1.0, 10.0], [[1, 0], [0.99, 0.1], [0, 1]])
    assert [t for t, _ in FrameIndex.load(ix.dump()).search([1, 0], k=2)] == [0.0, 10.0]
    assert FrameIndex.load(FrameIndex([], []).dump()).search([1, 0]) == []


@pytest.mark.parametrize("second,kept", [("white liquid (milk) poured from a bowl into the pan", False), ("condensed milk", True)])
def test_two_models_must_give_the_same_name_to_a_food_nobody_mentions(second, kept):
    """An emptied white bowl, as two real models described it."""
    guess = Item(id="i2", group="silent", name="condensed milk", start=5, end=6, event_ids=["e1"], confidence=0.8)
    said = [Mention(id="m1", kind="ingredient", first_word=0, last_word=0, start=1, end=2, quote="ghee", ingredient="ghee")]
    models = FakeModels(finding=looks(4, 6, ingredient=second, confidence=0.93))
    [item], *_ = investigate([guess], [], said, [E1], lambda t: jpeg(), 30, FrameIndex([4.0], [[1, 0, 0.5]]), models)
    assert item.included is kept


def test_the_search_index_is_kept_where_the_ask_box_looks():
    _, _, s3 = run(FakeModels(**GOOD), words=WORDS)
    assert FrameIndex.load(s3.files[f"work/{SUB}/{RID}/index.npz"]).search([1, 0, 0.5])


def test_one_failed_request_loses_nothing():
    """Each kind of request fails once. The recipe comes out the same."""
    failed = set()

    def flaky(name, handler):
        def call(prompt, tools):
            if name not in failed:
                failed.add(name)
                raise RuntimeError
            return handler(prompt, tools)
        return call

    again = run(FakeModels(**GOOD | {k: flaky(k, GOOD[k]) for k in ("speech", "sheet", "recipe")}), words=WORDS)[0]
    plain = run(FakeModels(**GOOD), words=WORDS)[0]
    assert failed == {"speech", "sheet", "recipe"} and not again.coverage.partial
    assert TimelineView(again).recipe().ingredients == TimelineView(plain).recipe().ingredients
    assert [s.text for s in again.steps] == [s.text for s in plain.steps]


def test_a_spent_budget_is_never_tried_again():
    calls = []

    def broke(prompt, tools):
        calls.append(1)
        raise llm.OutOfBudget

    words = parse_words(json.loads(transcript(("milk", 1))))
    with pytest.raises(RuntimeError):
        annotate(words, 20, FakeModels(speech=broke))
    assert len(calls) == 1


@pytest.mark.parametrize("number,unit,unclear", [("0.3", "0.9", True), ("0.9", "0.3", False)])
def test_only_a_garbled_number_is_doubted(number, unit, unclear):
    """Transcribe often marks a correct unit word low, so that alone proves nothing."""
    words = [Word(i=n, text=t, start=n, end=n + 0.5, confidence=float(c)) for n, (t, c) in enumerate(
        [("two", number), ("cup", unit), ("milk", "0.9")])]
    raw = {"steps": [], "mentions": [{"kind": "ingredient", "first_word": 0, "last_word": 2, "ingredient": "milk",
                                      "amount_first": 0, "amount_last": 1}]}
    _, [m], _ = annotate(words, 10, FakeModels(speech=lambda p, t: raw))
    assert m.heard == Quantity(source="heard", low=2, high=2, unit="cup") and m.unclear is unclear


def test_signals_notice_a_lasting_change():
    flat = [1.0] * 60
    jump = [*flat[:30], 40.0, *flat[31:]]
    sig = {"loud": [], "hiss": [], "motion": flat, "lasting": jump, "bright": [100] * 60}
    assert signals.candidates(sig, 5) == [15.0] and signals.silences(sig) == []
    assert signals.dark_spans({"bright": [100] * 10 + [2] * 10}) == [(5.0, 10.0)]


def test_contact_sheets_take_any_number_of_frames():
    for n in (1, 4, 9):
        assert contact_sheet([jpeg()] * n)[:2] == b"\xff\xd8"


def test_the_gateway_counts_what_a_failed_call_cost(monkeypatch):
    class Broken:
        event_loop_metrics = SimpleNamespace(accumulated_usage={"inputTokens": 1000, "outputTokens": 100})

        def __init__(self, **kw):
            pass

        def __call__(self, *a, **kw):
            raise RuntimeError

    monkeypatch.setattr("strands.Agent", Broken)
    gate = llm.Models(1)
    with pytest.raises(RuntimeError):
        gate.ask("vision", "", "", RawAmount)
    assert gate.budget.spent == pytest.approx(0.0045)
