import json
from types import SimpleNamespace

import pytest

from andaaz.contracts import Quantity, Word
from andaaz.engine import audit, llm, signals, stages
from andaaz.engine.align import align, best_part, fold, spans
from andaaz.engine.contracts import Doing, Event, Mention, Pour, RawAmount, RawReading, Rejected
from andaaz.engine.index import FrameIndex
from andaaz.engine.measure import accept
from andaaz.engine.read import windows
from andaaz.engine.reconcile import reconcile
from andaaz.engine.scan import close_look, scan
from andaaz.engine.settle import in_order, settle
from andaaz.engine.sheets import contact_sheet
from andaaz.engine.view import TimelineView
from andaaz.transcript import parse_words
from tests.kitchen import RID, SUB, FakeModels, jpeg, kitchen, transcript

WORDS = [("ab", 4), ("thoda", 4.5), ("sa", 5), ("ghee", 5.5), ("daalo", 6), ("do", 12), ("chammach", 12.5),
         ("cheeni", 13), ("paanch", 15), ("minute", 15.5)]


def ghee(**more):
    return {"ingredient": "ghee", "said_first": 1, "said_last": 3, "pour": 1, **more}


def sugar(**more):
    return {"ingredient": "sugar", "said_first": 7, "said_last": 7, "amount_first": 5, "amount_last": 6, "low": 9, "high": 9,
            "unit": "cup", **more}


def reading(prompt, tools, one=None, two=None):
    return {"steps": [
        {"title": "Melt the ghee", "first_word": 0, "last_word": 4, "start": 3, "end": 11, "text": "Melt {1} in a pan.",
         "foods": [one or ghee()]},
        {"title": "Add the sugar", "first_word": 5, "last_word": 9, "start": 11, "end": 19, "text": "Stir in {1}.",
         "foods": [two or sugar(), {"ingredient": "nonsense", "said_first": 90, "said_last": 99}],
         "times": [{"first_word": 8, "last_word": 9}]}]}


def sees_ghee(prompt, tools):
    return {"landed": [{"first": 5, "last": 6.5, "what": "golden liquid", "source": "spoon", "into": "pan", "sure": 0.9}]}


def nothing(prompt, tools):
    return {"landed": []}


def amount(prompt, tools):
    return {"visible": True, "low": 1, "high": 2, "unit": "tbsp", "scale_reference": "steel spoon", "confidence": 0.8}


def writer(prompt, tools):
    steps = json.loads(prompt.split("DATA\n")[1].split("\nFix these")[0])["steps"]
    return {"steps": [{"id": p["id"], "text": " ".join([f"Add {{item:{i}}} gently." for i in p["items"]]
                                                       + [f"Wait {{time:{t}}}." for t in p["times"]]) or "Stir well."}
                      for p in steps]}


def no_tiles(prompt, tools):
    return {"tiles": []}


def run(models, **world):
    event, s3 = kitchen(**world)
    ctx = stages.Run(stages.Files(s3, "b", event), event, models=models)
    return stages.run_all(ctx), ctx, s3


GOOD = dict(reading=reading, pours=sees_ghee, tiles=no_tiles, amount=amount, recipe=writer)


# --- whole runs --------------------------------------------------------------------------

def test_a_normal_video():
    tl, *_ = run(FakeModels(**GOOD), words=WORDS)
    recipe = TimelineView(tl).recipe()
    amounts = {i.name: i.quantity for i in recipe.ingredients}
    assert tl.mode == "full" and not tl.coverage.partial and audit.problems(tl) == []
    assert amounts["ghee"] == Quantity(source="seen", low=1, high=2, unit="tbsp")
    # Her words, not the model's claim of nine cups.
    assert amounts["sugar"] == Quantity(source="heard", low=2, high=2, unit="spoon")
    text = " ".join(s.instruction for s in recipe.steps)
    assert "1–2 tbsp ghee" in text and "2 spoons sugar" in text and "5 min" in text
    assert [s.title for s in tl.steps] == ["Melt the ghee", "Add the sugar"] and not tl.questions


def test_nobody_speaks():
    silent = {"steps": [{"title": "Melt the ghee", "start": 3, "end": 11, "text": "Melt {1}.", "foods": [
        {"ingredient": "ghee", "pour": 1}]}]}
    tl, *_ = run(FakeModels(**{**GOOD, "reading": lambda *a: silent}), audio=False)
    assert tl.mode == "visual_only" and TimelineView(tl).recipe().ingredients[0].name == "ghee" and tl.steps


def test_nothing_seen_falls_back_to_the_words():
    tl, *_ = run(FakeModels(**{**GOOD, "pours": nothing, "reading": lambda p, t: reading(p, t, ghee(pour=None))}), words=WORDS)
    assert tl.mode == "speech_only" and {i.name for i in tl.items} == {"ghee", "sugar"} and all(i.included for i in tl.items)
    assert {q.kind for q in tl.questions} == {"amount"}  # never "did she add ghee?": she said she did


def test_the_scan_is_down():
    """The reading still has pictures of its own."""
    tl, *_ = run(FakeModels(**{**GOOD, "pours": None, "reading": lambda p, t: reading(
        p, t, ghee(pour=None, lands_from=5, lands_to=6))}), words=WORDS)
    assert tl.mode == "full" and tl.items[0].start == 5 and tl.items[0].confidence < 0.75


def test_the_writer_is_down():
    tl, *_ = run(FakeModels(**{**GOOD, "recipe": None, "amount": None}), words=WORDS)
    recipe = TimelineView(tl).recipe()
    assert recipe.steps[0].instruction == "Melt ghee in a pan." and recipe.questions and audit.problems(tl) == []


def test_a_video_nobody_could_read_is_a_failure_not_an_empty_recipe():
    with pytest.raises(RuntimeError):
        run(FakeModels(), words=WORDS)


def test_a_video_without_cooking_is_turned_down_in_plain_words():
    with pytest.raises(Rejected, match="couldn't find any cooking"):
        run(FakeModels(**{**GOOD, "reading": lambda *a: {"steps": [], "missing": True}, "pours": nothing}), words=WORDS)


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
    assert sum(stages.CAPS.values()) + 20 * 0.006 < 4  # the longest video, with Transcribe in Mumbai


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
    assert models.asked.count("RawRecipe") == 2
    assert "water" not in TimelineView(tl).recipe().model_dump_json()


def test_a_failed_attempt_still_counts_towards_the_limit():
    event, s3 = kitchen(words=WORDS)
    models = FakeModels(**{**GOOD, "reading": None})
    caps = []

    def gate(cap, left):
        caps.append(round(cap, 2))
        models(cap, left)
        models.budget.spent = 0.5
        return models

    ctx = stages.Run(stages.Files(s3, "b", event), event, models=gate)
    for _ in range(2):
        with pytest.raises(RuntimeError):
            stages.resolve(ctx)
    assert caps == [1.6, 1.1]


def test_moments_that_do_not_exist_are_ignored():
    pours, _ = scan(lambda t: jpeg(), 3, FakeModels(pours=lambda *a: {"landed": [
        {"first": 90, "last": 91, "what": "gold", "source": "hand", "into": "pan", "sure": 1}]}))
    assert pours == []


@pytest.mark.parametrize("change", [
    {"visible": False}, {"confidence": 0.5}, {"scale_reference": None}, {"unit": "minutes"}, {"unit": "blorps"},
    {"low": 3, "high": 1}, {"low": 1, "high": 50}, {"low": 0, "high": 0}, {"low": None}])
def test_weak_estimates_become_unknown(change):
    assert accept(RawAmount(**{**amount(None, None), **change}), {}).source == "unknown"


def test_estimates_are_ranges_and_know_her_measures():
    q = accept(RawAmount(**{**amount(None, None), "low": 2, "high": 2, "unit": "Steel Katori"}), {"steel katori": 150})
    assert (q.low, q.high, q.unit) == (1.6, 2.5, "steel katori")


# --- putting words and pours together ----------------------------------------------------

def spoken(*words):
    return parse_words(json.loads(transcript(*words)))


def aligned(foods, words, pours=(), **step):
    raw = RawReading.model_validate({"steps": [{"title": "Cook", "start": 0, "end": 60, "text": " ".join(
        f"Add {{{n}}}." for n in range(1, len(foods) + 1)), "foods": foods, **step}]})
    return align([raw], words, list(pours), 60, 59.5)


def test_an_amount_whose_food_was_not_caught_is_not_given_to_the_next_one():
    """From a real recording: "a quarter spoon (name lost) and a little lemon juice"."""
    words = spoken(("वन", 1), ("फोर्थ", 1.5), ("चम्मच", 2), ("और", 3), ("थोड़ा", 3.5), ("नींबू", 4))
    [doing], mentions, *_ = aligned([{"ingredient": "lemon juice", "said_first": 5, "said_last": 5, "amount_first": 0,
                                      "amount_last": 2, "low": 0.25, "unit": "spoon"}], words)
    assert [(m.ingredient, m.heard and m.heard.low) for m in mentions] == [(None, 0.25), ("lemon juice", None)]
    assert doing.text == "Add {2}." and len(doing.foods) == 2


def test_an_amount_that_was_read_but_not_pointed_at_is_found_by_the_name():
    words = spoken(("एक", 1), ("छोटी", 1.5), ("साइज", 2), ("का", 2.5), ("कुकंबर", 3))
    food = {"ingredient": "cucumber", "said_first": 4, "said_last": 4, "low": 1, "high": 1, "unit": "pieces"}
    _, [m], *_ = aligned([food], words)
    assert m.heard == Quantity(source="heard", low=1, high=1, unit="pieces")
    _, [m], *_ = aligned([food | {"low": 3}], words)
    assert m.heard is None  # code could not find a three


@pytest.mark.parametrize("number,unit,unclear", [("0.3", "0.9", True), ("0.9", "0.3", False)])
def test_only_a_garbled_number_is_doubted(number, unit, unclear):
    """Transcribe often marks a correct unit word low, so that alone proves nothing."""
    words = [Word(i=n, text=t, start=n, end=n + 0.5, confidence=float(c)) for n, (t, c) in enumerate(
        [("two", number), ("cup", unit), ("milk", "0.9")])]
    _, [m], *_ = aligned([{"ingredient": "milk", "said_first": 2, "said_last": 2, "amount_first": 0, "amount_last": 1}], words)
    assert m.heard == Quantity(source="heard", low=2, high=2, unit="cup") and m.unclear is unclear


def test_a_step_is_shown_by_the_work_not_by_the_talk():
    words = spoken(*[(w, t) for t, w in enumerate("now we cut it. look what a colour. very nice fruit this is.".split())], ("done.", 48))
    step = Doing(title="Cut", text="Cut it.", start=0, end=50, words=(0, 12), film=(0, 3))
    assert best_part(step.model_copy(update={"show": (28.0, 38.0)}), words, 0, 50) == (28, 38)  # far from her words
    assert best_part(step.model_copy(update={"show": (2.0, 9.0)}), words, 0, 50) == (0, 9)  # both fit
    a, b = best_part(step.model_copy(update={"film": (0, 12)}), words, 0, 50)  # a few words, half a minute apart
    assert b - a <= 17


def test_food_she_only_tells_you_to_add_is_not_a_step_of_its_own():
    a, b = Doing(title="Fry", text="Fry {1}.", start=0, end=9, foods=[("m1", "e1")]), Doing(
        title="Forgotten", text="Add {1} first.", start=9, end=9.6, foods=[("m2", None)])
    [one] = fold([a, b], {"m2"})
    assert one.text == "Fry {1}. Add {2} first." and one.foods == [("m1", "e1"), ("m2", None)]


def test_steps_never_overlap_and_keep_their_pours():
    words = spoken(*[("w." if n % 8 == 7 else "w", n * 0.6) for n in range(100)])
    events = [Event(id="e1", kind="add", start=18, end=20, confidence=1), Event(id="e2", kind="add", start=31, end=33, confidence=1)]
    doings = [Doing(title="a", text="", start=0, end=25, words=(0, 47), foods=[(None, "e1")]),
              Doing(title="b", text="", start=25, end=60, words=(48, 99), foods=[(None, "e2")])]
    (a, b), (c, d) = spans(doings, words, events, 60)
    assert a <= 18 and 20 <= b <= c <= 31 and d >= 33 and [w for w in words if w.end <= b][-1].text == "w."


def test_long_videos_are_read_in_parts_cut_at_a_pause():
    words = spoken(*[("w." if n % 10 == 9 else "w", n * 0.6) for n in range(1200)])
    cuts = windows(words, 719.5)
    assert len(cuts) == 3 and cuts[0][1] == cuts[1][0] and cuts[-1][1] == 719.5
    assert any(w.end == cuts[0][1] and w.text == "w." for w in words)


def test_a_part_that_was_already_read_is_not_paid_for_again():
    event, s3 = kitchen(words=WORDS)
    models = FakeModels(**{**GOOD, "pours": nothing})
    ctx = stages.Run(stages.Files(s3, "b", event), event, models=models)
    stages.resolve(ctx)
    del s3.files[f"{ctx.files.base}/{ctx.files.run}/resolve.json"]
    stages.resolve(ctx)
    assert models.asked.count("RawReading") == 1


# --- the scan and the closer look -----------------------------------------------------------

def said(n, t, name):
    return Mention(id=f"m{n}", kind="ingredient", first_word=0, last_word=0, start=t, end=t + 1, quote="x", ingredient=name)


def pour(n, a, b, sure=0.9):
    return Pour(id=f"p{n}", start=a, end=b, sure=sure)


def seen(n, p, name, mention=None):
    return Event(id=f"e{n}", kind="add", start=p.start, end=p.end, ingredient=name, confidence=1, pour=p.id, mention_id=mention)


def tiles(*rows):
    return lambda *a: {"tiles": [{"t": t, "held": held, "action": action, "falls": "x"} for t, held, action in rows]}


def test_three_seasonings_in_six_seconds_each_get_their_own_moment():
    """From a real recording: the scan saw only the salt, and her voice runs six seconds late."""
    salt = pour(1, 184.5, 186)
    order = [("m1", None), ("m2", None), ("m3", "e1")]
    look = tiles((178.5, "glass bowl", "tips_in"), (179, "glass bowl", "tips_in"), (181, "steel spoon", "held_over"),
                 (183, "steel spoon", "held_over"), (184.5, "pink spoon", "tips_in"))
    events, _ = settle(order, [said(1, 182, None), said(2, 184, "lemon juice"), said(3, 187, "salt")],
                       [seen(1, salt, "salt", "m3")], [salt], lambda t: jpeg(), 220, FakeModels(tiles=look))
    when = {e.mention_id: e.start for e in events}
    assert when["m1"] == 178.5 and 180 < when["m2"] < 184.5 and when["m3"] == 184.5


def test_two_foods_cannot_both_be_sure_of_one_pour():
    p = pour(1, 50, 52)
    events, _ = settle([("m1", "e1"), ("m2", "e2")], [said(1, 50, "lemon"), said(2, 51, "salt")],
                       [seen(1, p, "lemon", "m1"), seen(2, p, "salt", "m2")], [p], lambda t: jpeg(), 100, FakeModels(tiles=no_tiles))
    assert all(e.confidence < 0.75 for e in events)


def test_water_is_not_taken_for_the_food_that_went_in_before_it():
    """From a real recording: the rice flakes at 20 s were put on the washing water at 24 s."""
    water = Event(id="e2", kind="transfer", start=24, end=26, confidence=1, pour="p1")
    look = tiles((20, "bowl", "held_over"), (24, "tap", "tips_in"), (25, "tap", "tips_in"))
    events, _ = settle([("m1", None)], [said(1, 21, "poha")], [water], [pour(1, 24, 26)], lambda t: jpeg(), 40, FakeModels(tiles=look))
    assert next(e for e in events if e.mention_id == "m1").start == 20


def test_a_food_nobody_mentions_needs_both_looks():
    p = pour(1, 5, 6)
    both, _ = settle([(None, "e1")], [], [seen(1, p, "salt")], [p], lambda t: jpeg(), 30, FakeModels(tiles=no_tiles))
    alone, _ = settle([(None, "e1")], [], [seen(1, p, "salt").model_copy(update={"pour": None})], [], lambda t: jpeg(), 30,
                      FakeModels(tiles=no_tiles))
    assert reconcile([], both)[0].included and not reconcile([], alone)[0].included


def test_at_most_three_closer_looks():
    names, order, events, pours = [], [], [], []
    for n in range(1, 11):
        names.append(said(n, n * 30, f"food {n}"))
        if n % 2:
            order.append((f"m{n}", None))
        else:
            pours.append(pour(n, n * 30, n * 30 + 1))
            events.append(seen(n, pours[-1], f"food {n}", f"m{n}"))
            order.append((f"m{n}", f"e{n}"))
    models = FakeModels(tiles=no_tiles)
    _, notes = settle(order, names, events, pours, lambda t: jpeg(), 400, models)
    assert models.asked.count("RawTiles") == 3 and notes


def test_waiting_foods_keep_their_order():
    found = [pour(1, 10, 11, 0.6), pour(2, 12, 13), pour(3, 14, 15)]
    assert [(n, p.start) for n, p in in_order([12, 14], found)] == [(0, 12), (1, 14)]
    assert in_order([], found) == [] and in_order([5], []) == []


def test_a_closer_look_tells_two_spoons_apart():
    found = close_look([k / 2 for k in range(10)], lambda t: jpeg(), FakeModels(tiles=tiles(
        (0, "steel spoon", "tips_in"), (0.5, "steel spoon", "tips_in"), (1, "pink spoon", "stirs"), (2, "glass bowl", "tips_in"),
        (90, "ghost", "tips_in"))), {})
    assert [(p.start, p.end) for p in found] == [(0, 0.5), (2, 2)]


def test_a_stretch_that_could_not_be_watched_is_a_gap():
    broken = iter([True, True])

    def some(prompt, tools):
        if prompt[0]["text"].startswith("Tiles from 0 ") and next(broken, False):
            raise RuntimeError
        return nothing(prompt, tools)

    pours, gaps = scan(lambda t: jpeg(), 99.5, FakeModels(pours=some))
    assert pours == [] and [(g.start, g.end) for g in gaps] == [(0, 40)]


def test_a_glimpse_of_the_bowls_does_not_move_the_real_addition():
    """From the first cloud run: pointing at the ghee at 0 s hid the spoonful at 8 s."""
    glimpse = Event(id="e1", kind="add", start=0, end=0.5, ingredient="ghee", confidence=0.85)
    real = Event(id="e2", kind="add", start=8, end=8.5, ingredient="ghee", confidence=0.98)
    said = Mention(id="m1", kind="ingredient", first_word=0, last_word=0, start=8.3, end=8.5, quote="ghee",
                   ingredient="ghee", tense="upcoming")
    [item] = reconcile([said], [glimpse, real])
    assert item.start == 8 and item.event_ids == ["e2", "e1"]


# --- smaller parts ----------------------------------------------------------------------------

def test_frame_search_spreads_out_and_survives_saving():
    ix = FrameIndex([0.0, 1.0, 10.0], [[1, 0], [0.99, 0.1], [0, 1]])
    assert [t for t, _ in FrameIndex.load(ix.dump()).search([1, 0], k=2)] == [0.0, 10.0]
    assert FrameIndex.load(FrameIndex([], []).dump()).search([1, 0]) == []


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

    again = run(FakeModels(**GOOD | {k: flaky(k, GOOD[k]) for k in ("reading", "pours", "recipe")}), words=WORDS)[0]
    plain = run(FakeModels(**GOOD), words=WORDS)[0]
    assert failed == {"reading", "pours", "recipe"} and not again.coverage.partial
    assert TimelineView(again).recipe().ingredients == TimelineView(plain).recipe().ingredients
    assert [s.text for s in again.steps] == [s.text for s in plain.steps]


def test_a_spent_budget_is_never_tried_again():
    calls = []

    def broke(prompt, tools):
        calls.append(1)
        raise llm.OutOfBudget

    with pytest.raises(RuntimeError):
        run(FakeModels(**{**GOOD, "reading": broke}), words=WORDS)
    assert len(calls) == 1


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
