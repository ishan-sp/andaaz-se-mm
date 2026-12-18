"""Score a saved engine timeline against labels made by hand before the engine ran."""
import argparse
import json
from pathlib import Path

SLACK_S = 1.0  # a label and an event this close are the same moment


def score(gold: dict, timeline: dict) -> dict:
    left = [e for e in timeline["events"] if e["kind"] == "add"]
    holder = {e: i for i in timeline["items"] for e in i["event_ids"]}  # one pour can span several events
    found = named = 0
    for label in gold["additions"]:
        hit = next((e for e in left if e["start"] <= label["end"] + SLACK_S and e["end"] >= label["start"] - SLACK_S), None)
        if hit:
            item = holder[hit["id"]]
            left = [e for e in left if holder[e["id"]] is not item]
            found += 1
            named += item["name"] == label["ingredient"]
    times = [c for c in gold["cues"] if "amount" in c]
    heard = [m["heard"] for label in times for m in timeline["mentions"] if m["heard"]
             and m["first_word"] <= label["last_word"] and label["first_word"] <= m["last_word"]]
    items = [i for i in timeline["items"] if not i["rejected"]]
    return {
        "additions_found": f"{found}/{len(gold['additions'])}",
        "additions_named": f"{named}/{len(gold['additions'])}",
        "extra_additions": len({holder[e["id"]]["id"] for e in left}),
        "spoken_times_exact": f"{sum(h['low'] == h['high'] == 5 and h['unit'] == 'min' for h in heard)}/{len(times)}",
        "ingredients": {i["name"] or "?": i["quantity"]["source"] for i in items},
        "cost_usd": round(sum(timeline["coverage"]["cost_usd"].values()), 4),
        "seconds_by_stage": timeline["coverage"]["seconds"],
    }


def main():
    here = Path(__file__).parent
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("timeline", type=Path, nargs="?", default=here / "observed.json")
    parser.add_argument("--gold", type=Path, default=here / "gold.json")
    args = parser.parse_args()
    gold, timeline = (json.loads(p.read_text(encoding="utf-8")) for p in (args.gold, args.timeline))
    print(json.dumps(score(gold, timeline), indent=2))


if __name__ == "__main__":
    main()
