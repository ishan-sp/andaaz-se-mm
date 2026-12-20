"""How it was made: what is kept of a run, and that keeping it can never cost the recipe."""
import json
from io import BytesIO

import pytest
from PIL import Image

from andaaz import sample
from andaaz.engine import llm, making
from andaaz.engine.contracts import RawAmount
from andaaz.engine.measure import refusal
from tests.test_engine_stages import GOOD, WORDS, run
from tests.kitchen import FakeModels, jpeg


def made_by(**world):
    tl, ctx, s3 = run(FakeModels(**GOOD), words=WORDS, **world)
    work = next(k for k in s3.files if k.endswith("/timeline.json")).removesuffix("timeline.json")
    return tl, json.loads(s3.files[work + "making.json"]), s3.files[work + "making.jpg"]


def test_a_run_keeps_its_calls_frames_and_scores():
    tl, made, picture = made_by()
    assert made["recorded"] and {c["for"] for c in made["calls"]} >= {"scan", "reading", "steps"}
    assert all(c["answer"] and c["stage"] and "cost" in c for c in made["calls"])
    assert {tuple(p["by"]) for p in made["pairs"]} == {("reading", "scan")} and [c["waiting"] for c in made["closer"]] == [["sugar"]]
    assert next(a for a in made["amounts"] if a["name"] == "ghee")["kept"] == "1–2 tbsp"
    board = made["frames"]
    with Image.open(BytesIO(picture)) as im:
        assert im.size == (board["width"] * 16, board["height"] * -(-len(board["times"]) // 16))
    assert set(made["stages"]) == {"speech", "vision", "resolve", "measure", "compose"}


def test_a_closer_look_shows_what_it_was_for_and_what_it_found():
    tiles = {"tiles": [{"t": 13.0, "held": "cup", "action": "tips_in"}, {"t": 13.5, "held": "cup", "action": "tips_in"}]}
    _, ctx, s3 = run(FakeModels(**GOOD | {"tiles": lambda *a: tiles}), words=WORDS)
    [look] = json.loads(s3.files[f"{ctx.files.base}/making.json"])["closer"]
    assert look["waiting"] == ["sugar"] and look["found"] == [{"name": "sugar", "start": 13.0, "end": 13.5}]


def test_failing_to_keep_it_never_costs_the_recipe(monkeypatch):
    monkeypatch.setattr(making, "build", lambda *a: 1 / 0)
    tl, *_ = run(FakeModels(**GOOD), words=WORDS)
    assert tl.steps


def test_a_long_video_keeps_at_most_240_frames_and_the_ones_used():
    made = {"calls": [{"times": [33.0, 1000.5]}], "map": [], "events": []}
    times = making.frame_times(made, 1199.5)
    assert len(times) <= 240 and {33.0, 1000.5, 0.0, 1199.5} <= set(times)


@pytest.mark.parametrize(("change", "why"), [
    ({"visible": False}, "can't be seen"), ({"confidence": 0.2}, "not sure"), ({"scale_reference": None}, "known size"),
    ({"high": 90}, "too wide"), ({"unit": "min"}, "kitchen measure"), ({}, None)])
def test_a_refused_estimate_says_why(change, why):
    raw = RawAmount(**{"visible": True, "low": 1, "high": 2, "unit": "tbsp", "scale_reference": "spoon", "confidence": 0.9}
                    | change)
    said = refusal(raw, {})
    assert said is None if why is None else why in said


def test_the_agents_tools_are_read_from_its_own_messages():
    agent = type("A", (), {"messages": [
        {"content": [{"toolUse": {"toolUseId": "1", "name": "search_frames", "input": {"query": "milk"}}}]},
        {"content": [{"toolResult": {"toolUseId": "1", "content": [{"text": "4.0s"}, {"image": {}}]}}]},
        {"content": [{"toolUse": {"toolUseId": "2", "name": "Finding", "input": {}}}]}]})()
    assert llm.tools_used(agent, "Finding") == [{"name": "search_frames", "input": {"query": "milk"}, "result": "4.0s"}]


def test_the_web_example_matches_the_sample():
    """Regenerate with: python -m andaaz.sample_making ../web/public/sample"""
    from pathlib import Path
    saved = json.loads((Path(__file__).parents[2] / "web/public/sample/making.json").read_text(encoding="utf-8"))
    fresh = making.build(sample.timeline(), {})
    assert saved["example"] and saved["recorded"]
    assert all(saved[k] == json.loads(json.dumps(fresh[k])) for k in ("mentions", "events", "pairs", "items", "steps"))


def test_pictures_that_are_gone_are_skipped():
    def frame(t):
        if t:
            raise FileNotFoundError
        return jpeg()
    assert making.storyboard(frame, [0.0, 0.5])[1]["times"] == [0.0]
