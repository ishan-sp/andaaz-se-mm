"""What the engine decides, on kitchens where we know the truth. Free: scripted answers stand in for the models.

    cd backend && .venv/Scripts/python ../evals/bench.py            # this checkout
    ... ../evals/bench.py --root ../../andaaz-before               # another checkout, for before and after

It measures the code around the models: reading amounts, matching, recovering, and admitting doubt. It says nothing
about how well a model sees or hears. evals/run.py does that, on a real video.
"""
import argparse
import json
import logging
import sys
from pathlib import Path

HERE = Path(__file__).parent

# Each line she speaks: (second, words, food, amount words, what a model would claim, extra)
# Each pour the camera sees: (from, to, food as the model names it, confidence)
# truth: what really went in, with the amount she used, or None if nobody can know it.
KITCHENS = {
    "Hindi, plainly said": dict(
        say=[(4, "do chammach ghee daalo", "ghee", "do chammach", (2, 2, "spoon"), {}),
             (14, "ek litre doodh", "milk", "ek litre", (1, 1, "litre"), {})],
        pours=[(5, 7, "ghee", .9), (15, 17, "milk", .9)], truth={"ghee": (2, "spoon"), "milk": (1, "litre")}),
    "Hindi with English spoons": dict(
        say=[(4, "दो टेबलस्पून घी", "ghee", "दो टेबलस्पून", (2, 2, "tbsp"), {}),
             (14, "एक टी स्पून नमक", "salt", "एक टी स्पून", (1, 1, "tsp"), {})],
        pours=[(5, 7, "ghee", .9), (15, 17, "salt", .9)], truth={"ghee": (2, "tbsp"), "salt": (1, "tsp")}),
    "Tamil": dict(
        say=[(4, "இரண்டு ஸ்பூன் நெய்", "ghee", "இரண்டு ஸ்பூன்", (2, 2, "spoon"), {}),
             (14, "அரை கப் சர்க்கரை", "sugar", "அரை கப்", (.5, .5, "cup"), {})],
        pours=[(5, 7, "ghee", .9), (15, 17, "sugar", .9)], truth={"ghee": (2, "spoon"), "sugar": (.5, "cup")}),
    "Bengali": dict(
        say=[(4, "দুই চামচ ঘি", "ghee", "দুই চামচ", (2, 2, "spoon"), {}),
             (14, "আড়াইশো গ্রাম চিনি", "sugar", "আড়াইশো গ্রাম", (250, 250, "g"), {})],
        pours=[(5, 7, "ghee", .9), (15, 17, "sugar", .9)], truth={"ghee": (2, "spoon"), "sugar": (250, "g")}),
    "She named the wrong food, then put it right": dict(
        say=[(4, "ab doodh", "milk", None, None, {}), (9, "nahi do cup dahi daala", "yogurt", "do cup", (2, 2, "cup"),
                                                     {"takes_back": "milk", "tense": "earlier"})],
        pours=[(4.5, 7, "yogurt", .9)], truth={"yogurt": (2, "cup")}),
    "She forgot to say it, and adds it at the end": dict(
        say=[(4, "do chammach ghee", "ghee", "do chammach", (2, 2, "spoon"), {}),
             (30, "maine ek cup doodh bhi daala tha", "milk", "ek cup", (1, 1, "cup"), {"tense": "afterthought"})],
        pours=[(5, 7, "ghee", .9), (18, 20, "milk", .9)], truth={"ghee": (2, "spoon"), "milk": (1, "cup")}),
    "The recording garbles the number": dict(  # she said saat (7); Transcribe was unsure and wrote saath (60)
        say=[(4, "saath badi chammach ghee", "ghee", "saath badi chammach", (60, 60, "tbsp"), {"unclear": [0]})],
        pours=[(5, 7, "ghee", .9)], truth={"ghee": (7, "tbsp")}),
    "A clear word that cannot be right": dict(  # she said ek chammach namak; it came out as cup
        say=[(4, "ek cup namak", "salt", "ek cup", (1, 1, "cup"), {})], pours=[(5, 7, "salt", .9)],
        usual={"salt": (1, 2, "tsp")}, truth={"salt": (1, "tsp")}),
    "One request about her words fails": dict(
        say=[(4, "do chammach ghee", "ghee", "do chammach", (2, 2, "spoon"), {})], pours=[(5, 7, "ghee", .9)],
        fail={"speech": 1}, truth={"ghee": (2, "spoon")}),
    "One request about the video fails": dict(
        say=[(1, "aaj halwa banega", None, None, None, {})], pours=[(5, 7, "ghee", .9), (20, 22, "milk", .9)],
        fail={"sweep": 1}, truth={"ghee": None, "milk": None}),
    "She says not to add salt": dict(
        say=[(4, "do chammach ghee", "ghee", "do chammach", (2, 2, "spoon"), {}),
             (14, "namak mat daalna", "salt", None, None, {"polarity": "not_added"})],
        pours=[(5, 7, "ghee", .9)], truth={"ghee": (2, "spoon")}),
    "One model imagines milk": dict(
        say=[(4, "do chammach ghee", "ghee", "do chammach", (2, 2, "spoon"), {})],
        pours=[(5, 7, "ghee", .9), (20, 21, "milk", .8)], agent={"milk": None}, truth={"ghee": (2, "spoon")}),
    "One food under two names": dict(
        say=[(4, "das kaju", "cashew", "das", (10, 10, "pieces"), {})],
        pours=[(5, 7, "cashew nuts", .9), (9, 10, "cashews", .9)], truth={"cashew": (10, "pieces")}),
    "Nobody speaks": dict(say=[], pours=[(5, 7, "ghee", .9), (20, 22, "carrot", .9)], truth={"ghee": None, "carrot": None}),
}


def scripted(kitchen: dict, world, contracts, llm):
    """Answers as a good model would, from the script above."""
    words, mentions = [], []
    for t, text, food, amount, claim, extra in kitchen["say"]:
        first, parts = len(words), text.split()
        words += [(w, t + k / 2, 0.3 if k in extra.get("unclear", ()) else 0.95) for k, w in enumerate(parts)]
        if food:
            m = {"kind": "ingredient", "first_word": first, "last_word": len(words) - 1, "ingredient": food,
                 **{k: v for k, v in extra.items() if k != "unclear"}}
            if amount:
                at = next(k for k in range(len(parts)) if " ".join(parts[k:]).startswith(amount))
                m |= {"amount_first": first + at, "amount_last": first + at + len(amount.split()) - 1,
                      "claimed_low": claim[0], "claimed_high": claim[1], "claimed_unit": claim[2]}
            mentions.append(m)
    left = dict(kitchen.get("fail", {}))

    class Scripted(world.FakeModels):
        def ask(self, role, system, prompt, schema, *, tools=(), max_tokens=0, about=None):
            kind = (about or {}).get("for")
            with self.lock:
                self.asked.append(schema.__name__)
                if left.get(kind):
                    left[kind] -= 1
                    raise TimeoutError("a passing failure")
            answer = self.reply(kind, prompt, {t.tool_name: t for t in tools}, about or {})
            with self.lock:
                self.calls.append({**(about or {}), "role": role, "at": 0, "seconds": 0, "cost": 0, "tokens": [0, 0], "tools": [],
                                   "answer": answer})
            return schema.model_validate(answer)

        def reply(self, kind, prompt, tools, about):
            if kind == "speech":
                a, b = about["words"]
                return {"steps": [{"id": "a", "first_word": 0, "last_word": len(words) - 1}] if a == 0 else [],
                        "mentions": [m for m in mentions if a <= m["first_word"] and m["last_word"] <= b]}
            if kind in ("sweep", "closeup"):
                hits = []
                for start, end, food, sure in kitchen["pours"]:
                    inside = [n for n, t in enumerate(about["times"], 1) if start <= t <= end]
                    if inside:
                        hits.append({"first_tile": inside[0], "last_tile": inside[-1], "kind": "add", "ingredient": food,
                                     "confidence": sure})
                return {"hits": hits}
            if kind == "case":
                return self.settle(about, tools)
            if kind == "amount":
                return {"visible": False, "confidence": 0.3}
            if kind == "steps":
                plan = json.loads(prompt.split("DATA\n")[1].split("\nFix these")[0])["plan"]
                usual = kitchen.get("usual", {})
                return {"steps": [{"id": p["id"], "text": " ".join([f"Add {{item:{i}}}." for i in p["items"]]) or "Stir."} for p in plan],
                        "typical": [{"item_id": i, "low": usual[n][0], "high": usual[n][1], "unit": usual[n][2]}
                                    for p in plan for i, n in p["items"].items() if n in usual]}
            raise RuntimeError("not scripted")

        def settle(self, about, tools):
            near = [p for p in kitchen["pours"] if p[0] - 3 <= about["start"] <= p[1] + 3]
            food = next((p for p in near if world.canonical(p[2]) == world.canonical(about["item"])), near[0] if near else None)
            tools["look_at_frames"]._tool_func(max(0, about["start"] - 2), about["start"] + 4)
            if food is None or food[2] in kitchen.get("agent", {}):
                return {"verdict": "not_found", "confidence": 0.9}
            return {"verdict": "found", "ingredient": food[2], "start": food[0], "end": food[1], "confidence": 0.9}

    return words, Scripted()


def cook(kitchen: dict) -> dict:
    from andaaz.contracts import Quantity  # noqa: F401  (fails early if the wrong checkout is on the path)
    from andaaz.engine import contracts, llm, stages, story
    from andaaz.engine.reconcile import canonical
    from tests import kitchen as world

    world.canonical = canonical
    spoken, models = scripted(kitchen, world, contracts, llm)
    event, s3 = world.kitchen([(w, t) for w, t, _ in spoken], seconds=36)
    if spoken:
        key = next(k for k in s3.files if k.endswith("transcript.json"))
        doc = json.loads(s3.files[key])
        for item, (_, _, sure) in zip(doc["results"]["items"], spoken):
            item["alternatives"][0]["confidence"] = str(sure)
        s3.files[key] = json.dumps(doc).encode()
    tl = stages.run_all(stages.Run(stages.Files(s3, "b", event), event, models=models))
    told = story.build(tl)
    listed = {i.name: i for i in told.ingredients}
    status = {a.id: a.status for a in told.additions}
    out = {"found": 0, "right": 0, "wrong_but_sure": 0, "wrong_and_flagged": 0, "asked": 0,
           "extra": len(set(listed) - set(kitchen["truth"])), "amounts": sum(v is not None for v in kitchen["truth"].values()),
           "foods": len(kitchen["truth"]), "calls": len(models.asked)}
    for name, amount in kitchen["truth"].items():
        line = listed.get(name)
        if line is None:
            continue
        out["found"] += 1
        if amount is None:
            continue
        got = [(a.low, a.unit) for a in line.total.amounts]
        if got == [amount]:
            out["right"] += 1
        elif not got:
            out["asked"] += 1
        elif all(status.get(a) == "sure" for a in line.additions):
            out["wrong_but_sure"] += 1
        else:
            out["wrong_and_flagged"] += 1
    return out


def spoken(name: str) -> dict:
    from andaaz.engine.numbers import parse_amount

    def same(q, row) -> bool:  # 0.25 kg and 250 g are the same amount
        size = {"kg": ("g", 1000), "litre": ("ml", 1000)}
        (a, x), (b, y) = size.get(q.unit, (q.unit, 1)), size.get(row[3], (row[3], 1))
        return a == b and abs(q.low * x - row[1] * y) < 0.01 and abs(q.high * x - row[2] * y) < 0.01

    table = {}
    for language, rows in json.loads((HERE / name).read_text(encoding="utf-8")).items():
        if language == "about":
            continue
        read = [parse_amount(text) for text, *_ in rows]
        right = sum(bool(q) and same(q, r) for q, r in zip(read, rows))
        table[language] = {"right": right, "wrong": sum(map(bool, read)) - right, "of": len(rows)}
    return table


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--root", type=Path, default=HERE.parent, help="the checkout to measure")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    sys.path[:0] = [str(args.root.resolve() / "backend" / "src"), str(args.root.resolve() / "backend")]
    sys.stdout.reconfigure(encoding="utf-8")
    logging.disable(logging.CRITICAL)
    read, held, kitchens = spoken("spoken.json"), spoken("heldout.json"), {name: cook(k) for name, k in KITCHENS.items()}
    total = {k: sum(r[k] for r in kitchens.values()) for k in next(iter(kitchens.values()))}
    if args.json:
        print(json.dumps({"spoken": read, "heldout": held, "kitchens": kitchens, "total": total}, ensure_ascii=False, indent=1))
        return
    print("Spoken amounts read by code: our phrases, then phrases a model wrote without seeing our word lists")
    everything = {k: sum(r[k] for r in read.values()) for k in ("right", "wrong", "of")}
    unseen = {k: sum(r[k] for r in held.values()) for k in ("right", "wrong", "of")}
    for language, r in [*read.items(), ("all  ", everything)]:
        h = unseen if language == "all  " else held.get(language)
        print(f"  {language}  {r['right']:>2}/{r['of']:<2}  misread {r['wrong']:<4}"
              + (f"{h['right']:>2}/{h['of']:<2}  misread {h['wrong']}" if h else ""))
    print()
    print("Kitchens                                        foods  amounts  wrong, shown as sure  wrong, flagged  extra  calls")
    for name, r in [*kitchens.items(), ("All", total)]:
        print(f"  {name:<44} {r['found']:>3}/{r['foods']:<2} {r['right']:>4}/{r['amounts']:<2} {r['wrong_but_sure']:>14}"
              f" {r['wrong_and_flagged']:>18} {r['extra']:>10} {r['calls']:>6}")


if __name__ == "__main__":
    main()
