"""The failure cases, each tied to the tests that prove it, with a tick or a cross. Free: no models are called.

    cd backend && .venv/Scripts/python ../evals/suite.py

Then the three paid runs on a real video, already scored by evals/score.py and saved in evals/runs.
"""
import json
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from tempfile import TemporaryDirectory

HERE = Path(__file__).parent
E = "test_engine_"
CASES = {
    "What she says": [
        ("Says it long before she adds it", [E + "core::test_an_announcement_is_matched_forwards"]),
        ("Remembers it only afterwards", [E + "core::test_an_afterthought_is_matched_backwards", E + "core::test_what_she_forgot_to_say_joins_the_moment_it_went_in"]),
        ("Forgets it, and tells you to add it", [E + "stages::test_food_she_only_tells_you_to_add_is_not_a_step_of_its_own"]),
        ("Says milk, means curd, corrects herself", [E + "core::test_milk_that_was_really_curd_is_one_ingredient"]),
        ("Gives two different amounts", [E + "core::test_two_different_spoken_amounts_are_not_picked_between", E + "story::test_two_then_no_three_offers_both_numbers"]),
        ("Says do not add sugar", [E + "core::test_do_not_add_sugar_never_adds_sugar"]),
        ("Uses two names for one food", [E + "core::test_two_names_for_one_food"]),
        ("The number is garbled in the recording", [E + "core::test_a_garbled_number_is_kept_and_asked_about_until_she_settles_it"]),
        ("The amount is heard, the food's name is not", [E + "stages::test_an_amount_whose_food_was_not_caught_is_not_given_to_the_next_one"]),
        ("Does not speak at all", [E + "stages::test_nobody_speaks"]),
    ],
    "What the camera sees": [
        ("Adds something without saying it", [E + "core::test_a_silent_addition_is_kept"]),
        ("Three spices in six seconds", [E + "stages::test_three_seasonings_in_six_seconds_each_get_their_own_moment"]),
        ("Two foods claim one pour", [E + "stages::test_two_foods_cannot_both_be_sure_of_one_pour"]),
        ("Shows the bowls before she cooks", [E + "stages::test_a_glimpse_of_the_bowls_does_not_move_the_real_addition"]),
        ("One bowl tipped three times", [E + "guide::test_one_bowl_tipped_three_times_is_one_moment"]),
    ],
    "What a model gets wrong": [
        ("Makes up an amount", [E + "stages::test_a_writer_that_invents_amounts_is_replaced_by_code", E + "core::test_anything_without_evidence_is_caught"]),
        ("Points to a moment that does not exist", [E + "stages::test_moments_that_do_not_exist_are_ignored"]),
        ("Gives a weak estimate", [E + "stages::test_weak_estimates_become_unknown"]),
    ],
    "What breaks": [
        ("The scan is down", [E + "stages::test_the_scan_is_down"]),
        ("The writer is down", [E + "stages::test_the_writer_is_down"]),
        ("One request fails", [E + "stages::test_one_failed_request_loses_nothing"]),
        ("A stage is retried", [E + "stages::test_a_retry_pays_only_for_what_is_missing"]),
        ("The spending limit is reached", [E + "stages::test_the_budget_refuses_before_spending", E + "stages::test_a_spent_budget_is_never_tried_again"]),
        ("The video has no cooking in it", [E + "stages::test_a_video_without_cooking_is_turned_down_in_plain_words"]),
    ],
}


def run() -> dict[str, list[tuple[str, int, int]]]:
    """(case, passed, checks) by group. A case passes only if every check behind it ran and passed."""
    names = [t for rows in CASES.values() for _, tests in rows for t in tests]
    with TemporaryDirectory() as folder:
        report = Path(folder) / "r.xml"
        args = [f"tests/{t.replace('::', '.py::')}" for t in names]
        subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", f"--junitxml={report}", *args],
                       cwd=HERE.parent / "backend", capture_output=True)
        ran: dict[str, list[bool]] = {}
        for c in ET.parse(report).iter("testcase"):
            ran.setdefault(f"{c.get('classname').split('.')[-1]}::{c.get('name').split('[')[0]}", []).append(len(c) == 0)
    return {g: [(case, sum(sum(ran.get(t, [])) for t in tests), sum(len(ran.get(t, [])) or 1 for t in tests)) for case, tests in rows]
            for g, rows in CASES.items()}


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    groups = run()
    for group, rows in groups.items():
        print(f"\n{group}")
        for case, ok, of in rows:
            print(f"  {'✓' if ok == of else '✗'} {case:<46} {ok}/{of}")
    rows = [r for g in groups.values() for r in g]
    print(f"\n{sum(a == b for _, a, b in rows)} of {len(rows)} cases, {sum(a for _, a, _ in rows)} of {sum(b for *_, b in rows)} checks")
    saved = HERE / "runs" / "poha.json"
    if saved.exists():
        runs = json.loads(saved.read_text(encoding="utf-8"))["runs"]
        print("\nCucumber poha, the whole engine on Bedrock")
        for key in runs[0]["scores"]:
            print(f"  {key:<34}" + "".join(f"{str(r['scores'][key]):>9}" for r in runs))
    sys.exit(any(a != b for _, a, b in rows))


if __name__ == "__main__":
    main()
