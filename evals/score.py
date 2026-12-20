"""Scores a Story against a truth file made by hand. Standard library only, no models, no network.

  python score.py truth-poha.json old=../kumbhar/story.json v3=../kumbhar/story3.json --words ../kumbhar/making.json
  add --json out.json to keep the numbers, --detail for what is wrong.

--words takes a making.json ("words": [[start, end, text]]) or a Transcribe file. Without it the Story's own subtitle
lines are used: overlaps and sentences are still measured, cuts inside a word are not.
Names are compared by word, longest accepted name first, so no engine's own synonyms are trusted.
"""
import argparse
import json
import re
import sys
from itertools import combinations
from statistics import mean

ENDS = ("।", ".", "?", "!", "॥", "۔")
UNITS = {"tsp": "spoon", "tbsp": "spoon", "teaspoon": "spoon", "tablespoon": "spoon", "spoons": "spoon", "bowl": "katori",
         "cup": "katori", "glass": "katori", "piece": "pieces", "": "pieces", "whole": "pieces"}
NEEDS_VIDEO = re.compile(r"\b(as shown|shown (here|in)|(in|like|from|see|watch) (the|this|her) (clip|video|step|picture)|"
                         r"like the (clip|video)|watch this|looks like this|on screen|see the video)\b", re.I)
# the lower bar is "at least"; (name, True) means higher is better
GATES = [("ingredient recall %", 100, True), ("ingredient precision %", 100, True), ("advised foods kept %", 100, True),
         ("additions at a real pour %", 90, True), ("phantom additions", 0, False), ("pour error mean s", 1.0, False),
         ("said amounts right %", 90, True), ("food in right step %", 100, True), ("clip shows its pours %", 95, True),
         ("actions told and shown %", 90, True), ("clip overlap s", 0, False), ("words heard in 2 clips", 0, False),
         ("cuts inside a word", 0, False), ("cuts inside a sentence", 2, False), ("questions on foods that went in", 0, False),
         ("needless amount questions", 0, False), ("steps that need the video", 0, False), ("steps not in English", 0, False)]


def stem(word):
    for end, new in (("leaves", "leaf"), ("leave", "leaf"), ("chillies", "chilli"), ("chilies", "chili"), ("oes", "o"), ("ies", "y")):
        if word.endswith(end):
            return word[:-len(end)] + new
    return word[:-1] if len(word) > 3 and word.endswith("s") and not word.endswith("ss") else word


def tokens(name):
    return [stem(w) for w in re.findall(r"[^\W\d_]+", re.sub(r"\(.*?\)", " ", (name or "").lower()))]


def foods_in(name, truth):
    """Truth foods that one shown name covers, and the parts that are nothing in the truth."""
    found, wrong = [], []
    for part in re.split(r"\band\b|[,/&+]", re.sub(r"\(.*?\)", " ", (name or "").lower())):
        have, best = tokens(part), None
        if not have:
            continue
        for food in truth["foods"]:
            for other in food["names"]:
                want = tokens(other)
                for k in range(len(have) - len(want) + 1):
                    if have[k:k + len(want)] == want:
                        key = (len(want), k + len(want))  # longest name; then the last word, the head in English
                        if best is None or key > best[0]:
                            best = key, food["id"]
        found.append(best[1]) if best else wrong.append(part.strip())
    return found, wrong


def gap(a, b):
    return max(0.0, a[0] - b[1], b[0] - a[1])


def middle(a):
    return (a[0] + a[1]) / 2


def covered(part, clips):
    """How much of a moment is inside a set of clips, 0 to 1."""
    marks = [part[0] + (part[1] - part[0]) * (k + 0.5) / 40 for k in range(40)]
    return sum(any(a <= t <= b for a, b in clips) for t in marks) / 40


def amount_verdict(total, truths):
    """exact, close (same kind of measure and the ranges touch), wrong, or missing"""
    rows = total.get("amounts", [])
    if not rows:
        return "missing"
    if total.get("unknown") or len(rows) > 1:
        return "wrong"
    a, verdict = rows[0], "wrong"
    unit = a["unit"].lower().strip()
    for low, high, want in truths:
        if abs(a["low"] - low) <= 0.1 * low and abs(a["high"] - high) <= 0.1 * high and (
                unit == want or UNITS.get(unit, unit) == want == "pieces"):
            return "exact"
        if UNITS.get(unit, unit) == UNITS.get(want, want) and a["low"] <= high * 1.1 and a["high"] >= low * 0.9:
            verdict = "close"
    return verdict


def load_words(path):
    doc = json.load(open(path, encoding="utf-8"))
    if "words" in doc:
        return [(float(w[0]), float(w[1]), w[2]) for w in doc["words"]]
    out = []
    for item in doc["results"]["items"]:
        text = item["alternatives"][0]["content"]
        if item["type"] == "punctuation" and out:
            out[-1] = (*out[-1][:2], out[-1][2] + text)
        elif item["type"] != "punctuation":
            out.append((float(item["start_time"]), float(item["end_time"]), text))
    return out


def sentences_of(words):
    out, row = [], []
    for n, w in enumerate(words):
        row.append(w)
        if n == len(words) - 1 or w[2].endswith(ENDS) or words[n + 1][0] - w[1] > 1.2:
            out.append(row)
            row = []
    return out


def cuts(clips, words, duration):
    """(edges inside a word, edges inside a sentence, how many of those are at a breath or comma)"""
    inside, broken, breath, where = 0, 0, 0, []
    for edge in (t for c in clips for t in c):
        if edge <= 0.05 or edge >= duration - 0.05:
            continue
        inside += any(a + 0.05 < edge < b - 0.05 for a, b, _ in words)
        for s in sentences_of(words):
            before, after = [w for w in s if middle(w[:2]) < edge], [w for w in s if middle(w[:2]) >= edge]
            if before and after:
                broken += 1
                soft = before[-1][2].endswith(",") or after[0][0] - before[-1][1] >= 0.3
                breath += soft
                where.append(f"{edge:.1f}s{' (breath)' if soft else ''} after '{before[-1][2]}'")
    return inside, broken, breath, where


def score(story, truth, words):
    out, notes, tol = {}, [], truth.get("tolerance_s", 3.0)
    foods = {f["id"]: f for f in truth["foods"]}
    real = [f for f in foods if not foods[f].get("advised")]
    advised = [f for f in foods if foods[f].get("advised")]
    pct = lambda n, d: round(100 * n / d, 1) if d else None

    # 1. the shopping list
    shown, wrong, lines = [], [], {}
    for line in story["ingredients"]:
        hit, bad = foods_in(line["name"], truth)
        shown += hit
        wrong += bad
        for f in hit:
            lines.setdefault(f, []).append((line, len(hit)))
    out["ingredient recall %"] = pct(len(set(shown) & set(real)), len(real))
    out["ingredient precision %"] = pct(len(set(shown)), len(shown) + len(wrong))
    out["advised foods kept %"] = pct(len(set(shown) & set(advised)), len(advised))
    if missed := sorted(set(foods) - set(shown)):
        notes.append("missing foods: " + ", ".join(missed))
    if wrong:
        notes.append("foods that are not in the dish: " + ", ".join(wrong))

    # 2. when they go in. Additions that are only asked about are not claims, so they are left out here.
    claims, errors, phantom, good, found = [], [], [], 0, set()
    for a in (a for a in story["additions"] if a["status"] != "ask"):
        hit, _ = foods_in(a["name"], truth)
        when = (a["start"], a["end"])
        timed = [f for f in hit if foods[f]["landings"]]
        if hit and not timed:
            claims.append((a, hit, None))
            continue
        if not hit:
            phantom.append(f"{a['name']} {when[0]:g}s")
            continue
        near = min((l for f in timed for l in foods[f]["landings"]), key=lambda l: (gap(when, l), abs(middle(when) - middle(l))))
        claims.append((a, hit, near))
        off = gap(when, near)
        errors.append(off)
        if off <= tol and when[1] - when[0] <= 4 * max(near[1] - near[0], 1.5):
            good += 1
            found |= set(timed)
        else:
            phantom.append(f"{a['name']} {when[0]:g}-{when[1]:g}s, really {near[0]:g}-{near[1]:g}s")
            for other in real:
                if other not in hit and any(gap(when, l) == 0 for l in foods[other]["landings"]):
                    phantom[-1] += f" (that moment is {other})"
    out["additions at a real pour %"] = pct(good, good + len(phantom))
    out["phantom additions"] = len(phantom)
    out["foods with a right pour %"] = pct(len(found), len(real))
    out["pour error mean s"] = round(mean(errors), 2) if errors else None
    out["pour error worst s"] = round(max(errors), 2) if errors else None
    if phantom:
        notes.append("pours at the wrong time: " + "; ".join(phantom))

    # 3. how much
    verdicts = {}
    for f in real:
        want, rows = foods[f]["amounts"], lines.get(f)
        if not want:
            if rows and any(a["source"] == "heard" for a, hit, _ in claims if f in hit):
                notes.append(f"{f}: shown as said, but the cook gives no amount")
            continue
        verdicts[f] = "missing" if not rows else amount_verdict(rows[0][0]["total"], want) if len(rows) == 1 else "wrong"
    out["said amounts right %"] = pct(sum(v == "exact" for v in verdicts.values()), len(verdicts))
    out["said amounts close %"] = pct(sum(v == "close" for v in verdicts.values()), len(verdicts))
    if bad := [f"{f} {v}" for f, v in verdicts.items() if v != "exact"]:
        notes.append("amounts: " + ", ".join(bad))

    # 4. steps, text and clips on one clock
    steps = story["steps"]
    clips = {s["id"]: [(c["start"], c["end"]) for c in s.get("shots") or []] or [(s["start"], s["end"])] for s in steps}
    text = {s["id"]: f"{s.get('title') or ''}. {s['text']} {s.get('look_for') or ''}".lower() for s in steps}
    span = {s["id"]: [(s["start"], s["end"])] for s in steps}
    right, seen, judged, misplaced = 0, 0, 0, []
    placed = []
    for a, hit, near in claims:
        if near is None:
            continue
        judged += 1
        home = a.get("step_id")
        ok, vis = home in span and covered(near, span[home]) >= 0.5, home in clips and covered(near, clips[home]) >= 0.75
        right += ok
        seen += vis
        placed.append((next((n for n, s in enumerate(steps) if s["id"] == home), -1), middle(near)))
        if not ok or not vis:
            misplaced.append(f"{a['name']} ({home}: {'right step, clip misses the pour' if ok else 'pour is not in this step'})")
    out["food in right step %"], out["clip shows its pours %"] = pct(right, judged), pct(seen, judged)
    out["order mistakes"] = sum((i - j) * (a - b) < 0 for (i, a), (j, b) in combinations(placed, 2))
    told, both, lost = 0, 0, []
    for m in truth["moments"]:
        says = [s for s in text if all(re.search(p, text[s]) for p in m["say"])]
        shows = [s for s in says if covered(m["at"], clips[s]) >= 0.6]
        told += bool(says)
        both += bool(shows)
        if not shows:
            lost.append(f"{m['id']} ({'told, other clip' if says else 'not told'})")
    out["actions told %"], out["actions told and shown %"] = pct(told, len(truth["moments"])), pct(both, len(truth["moments"]))
    if misplaced:
        notes.append("food and step: " + "; ".join(misplaced))
    if lost:
        notes.append("actions: " + "; ".join(lost))

    # 5. the clips against each other and against the voice
    flat = [c for rows in clips.values() for c in rows]
    out["clip overlap s"] = round(sum(max(0, min(b, d) - max(a, c)) for (i, x), (j, y) in combinations(clips.items(), 2)
                                      for a, b in x for c, d in y), 1)
    real_words = words is not None
    words = words or [(l["start"], l["end"], l["text"]) for l in story.get("lines", [])]
    out["words heard in 2 clips"] = sum(sum(any(a <= middle(w[:2]) <= b for a, b in rows) for rows in clips.values()) > 1 for w in words)
    inside, broken, breath, where = cuts(flat, words, story["duration"])
    out["cuts inside a word"] = inside if real_words else None
    out["cuts inside a sentence"], out["  of them at a breath"] = broken, breath
    if where:
        notes.append("cuts inside a sentence: " + "; ".join(where))
    lengths = [sum(b - a for a, b in rows) for rows in clips.values()]
    out["clip length longest s"] = round(max(lengths), 1) if lengths else None

    # 6. the short film
    film = (story.get("films") or {}).get("short")
    if film:
        rows = [(c["start"], c["end"]) for c in film["cuts"]]
        out["film length s"] = round(film["seconds"], 1)
        out["film shows pours %"] = pct(sum(any(covered(l, rows) >= 0.6 for l in foods[f]["landings"]) for f in real), len(real))
        out["film shows actions %"] = pct(sum(covered(m["at"], rows) >= 0.6 for m in truth["moments"]), len(truth["moments"]))
        a, b, _, _ = cuts(rows, words, story["duration"])
        out["film cuts in word/sentence"] = f"{a if real_words else '-'}/{b}"

    # 7. questions and text that stands alone
    names = {a["id"]: a["name"] for a in story["additions"]}
    asked = [(q, foods_in(names.get(q["addition"]), truth)[0]) for q in story["questions"]]
    out["questions"] = len(asked)
    out["questions on foods that went in"] = sum(q["kind"] in ("was_it_added", "which_one", "what_was_this") and bool(set(f) & set(real)) for q, f in asked)
    out["questions on foods not in dish"] = sum(not f for _, f in asked)
    out["needless amount questions"] = sum("amount" in q["kind"] and any(foods[x]["amounts"] for x in f) for q, f in asked)
    needs = [s["id"] for s in steps if NEEDS_VIDEO.search(text[s["id"]])]
    out["steps"] = len(steps)
    out["steps that need the video"] = len(needs)
    # any letter outside Latin: the recipe text is English
    out["steps not in English"] = sum(bool(re.search(r"[^\W\d_]", re.sub(r"[\u0000-\u024f]", "", text[s["id"]]))) for s in steps)
    if needs:
        notes.append("need the video: " + ", ".join(needs))

    # 8. is doubt shown where it belongs: a wrong claim marked "sure" is worse than one marked "check"
    sure = [a for a, _, near in claims if a["status"] == "sure" and near and gap((a["start"], a["end"]), near) > tol]
    out["wrong pours marked sure"] = len(sure)
    failed = [g for g, bar, up in GATES if out.get(g) is not None and (out[g] < bar if up else out[g] > bar)]
    out["gates passed"] = f"{len(GATES) - len(failed)}/{len(GATES)}"
    return out, notes, failed


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("truth")
    p.add_argument("stories", nargs="+", help="label=path")
    p.add_argument("--words")
    p.add_argument("--json")
    p.add_argument("--detail", action="store_true")
    a = p.parse_args()
    truth, words, results = json.load(open(a.truth, encoding="utf-8")), load_words(a.words) if a.words else None, {}
    for entry in a.stories:
        label, _, path = entry.rpartition("=")
        results[label or path] = score(json.load(open(path, encoding="utf-8")), truth, words)
    bars = {g: f"{'>=' if up else '<='} {bar:g}" for g, bar, up in GATES}
    print("| measure | pass at | " + " | ".join(results) + " |\n|---|---|" + "---|" * len(results))
    for key in dict.fromkeys(k for r, _, _ in results.values() for k in r):
        cells = [("-" if r.get(key) is None else str(r[key])) + (" FAIL" if key in failed else "") for r, _, failed in results.values()]
        print(f"| {key} | {bars.get(key, '')} | " + " | ".join(cells) + " |")
    if a.detail:
        for label, (_, notes, _) in results.items():
            print(f"\n{label}\n" + "\n".join(f"- {n}" for n in notes))
    if a.json:
        json.dump({k: {"scores": r, "notes": n, "failed": f} for k, (r, n, f) in results.items()}, open(a.json, "w", encoding="utf-8"), ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
