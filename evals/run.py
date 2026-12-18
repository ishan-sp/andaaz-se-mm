"""Score a saved cue/reading result against independently annotated word spans."""

import argparse
import json
from pathlib import Path


def score(gold: list[dict], predictions: list[dict]) -> dict:
    remaining = predictions.copy()
    matched = covered = comparable = measured = 0
    for label in gold:
        overlaps = [
            row for row in remaining
            if row["kind"] == label["kind"]
            and row["first_word"] <= label["last_word"]
            and label["first_word"] <= row["last_word"]
        ]
        quantity = {}
        if overlaps:
            row = max(overlaps, key=lambda row: min(row["last_word"], label["last_word"])
                      - max(row["first_word"], label["first_word"]))
            remaining.remove(row)
            matched += 1
            quantity = row.get("quantity") or {}
        if "amount" in label:
            measured += 1
            if quantity.get("source") not in (None, "unknown") and quantity.get("unit") == label["unit"]:
                comparable += 1
                covered += quantity["low"] <= label["amount"] <= quantity["high"]
    return {
        "matched_cues": matched,
        "gold_cues": len(gold),
        "cue_recall": matched / len(gold) if gold else None,
        "known_gold_amounts": measured,
        "comparable_amounts": comparable,
        "range_coverage": covered / comparable if comparable else None,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("predictions", type=Path, nargs="?", default=Path(__file__).with_name("observed.json"),
                        help="JSON with cues, ingredient_sources and processing_seconds")
    parser.add_argument("--gold", type=Path, default=Path(__file__).with_name("gold.json"))
    args = parser.parse_args()
    gold = json.loads(args.gold.read_text())
    predictions = json.loads(args.predictions.read_text())
    metrics = score(gold["cues"], predictions["cues"])
    sources = predictions["ingredient_sources"]
    print(json.dumps({
        **metrics,
        "ingredient_unknown_share": sources.count("unknown") / len(sources) if sources else None,
        "processing_seconds": predictions["processing_seconds"],
    }, indent=2))


if __name__ == "__main__":
    main()
