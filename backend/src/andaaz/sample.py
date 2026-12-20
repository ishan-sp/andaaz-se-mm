"""A made-up kitchen with every kind of ambiguity, for trying the app without a real recording."""
from .contracts import Quantity, Word
from .engine import audit, questions
from .engine.contracts import Asked, Coverage, Doing, Event, Gap, Help, Laid, Mention, RawRecipe, Timeline, Typical
from .engine.reconcile import reconcile
from .engine.story import Story, build

TITLE = "Gajar ka halwa (sample data)"
SECONDS = 120


LAID = [Laid(name="carrot", preparation="grated", frame=2), Laid(name="sugar", frame=2), Laid(name="milk", frame=2),
        Laid(name="khoya", preparation="crumbled", frame=2)]
HELP = Help(
    covers="stops_early", missing="The video ends before the halwa has dried out and the ghee separates.",
    minutes_low=45, minutes_high=60, serves_low=4, serves_high=6,
    problems=[{"step": "s3", "problem": "The milk sticks to the bottom.",
               "rescue": "Lower the heat and scrape the pan every minute."},
              {"step": None, "problem": "The halwa stays watery.", "rescue": "Keep cooking without a lid, stirring often."}],
    swaps=[{"ingredient": "ghee", "instead": "unsalted butter", "changes": "Less nutty, and it browns sooner."}],
    keep="Cool it, cover it and keep it in the fridge for up to 3 days.")

# Each question in Hindi, by what it asks and about which food.
HERS = {
    ("what_was_this", None): "यहाँ आपने क्या डाला था?",
    ("was_it_added", "raisin"): "क्या यहाँ आपने किशमिश डाली थी?",
    ("which_amount", "sugar"): "चीनी के आपने दो माप बताए थे। सही कौन सा है?",
    ("same_or_more", "milk"): "यहाँ जो और दूध डाला, वो उसी 1 लीटर में से था या अलग से?",
    ("amount", "cardamom"): "यहाँ इलायची कितनी डाली थी?",
    ("amount", "cashew"): "यहाँ काजू कितने डाले थे?",
    ("amount", "saffron"): "यहाँ केसर कितना डाला था?",
}


def _said(low, unit, high=None):
    return Quantity(source="heard", low=low, high=low if high is None else high, unit=unit)


def timeline() -> Timeline:
    # (time, words, kind, ingredient, tense, polarity, amount)
    speech = [
        (2, "aaj gajar ka halwa banayenge", None, None, None, None, None),
        (4, "chaar logon ke liye", "serves", None, "now", "added", "serves four people"),
        (8, "do chammach ghee", "ingredient", "ghee", "now", "added", _said(2, "tbsp")),
        (12, "dheemi aanch par", "heat", None, "now", "added", "low heat"),
        (20, "gajar daal do", "ingredient", "carrot", "now", "added", None),
        (24, "kaddukas ki hui", "prep", "carrot", "now", "added", "grated"),
        (30, "paanch minute bhuno", "duration", None, "now", "added", _said(5, "min")),
        (34, "jab tak rang gehra na ho jaye", "doneness", None, "now", "added", None),
        (44, "ek litre doodh", "ingredient", "milk", "now", "added", _said(1, "litre")),
        (50, "dheere dheere daalna warna phat jayega", "tip", None, "now", "added",
         "Pour the milk slowly, or it will split."),
        (66, "aadha cup cheeni", "ingredient", "sugar", "now", "added", _said(0.5, "cup")),
        (69, "nahi paun cup cheeni", "ingredient", "sugar", "now", "added", _said(0.75, "cup")),
        (77, "ab thodi dalchini", "ingredient", "cinnamon", "upcoming", "added", None),
        (80, "nahi thoda sa elaichi", "ingredient", "cardamom", "now", "added", None),
        (88, "ek chammach ghee aur", "ingredient", "ghee", "now", "added", _said(1, "tbsp")),
        (96, "kaju chaho to daalo", "ingredient", "cashew", "now", "optional", None),
        (104, "namak mat daalna", "ingredient", "salt", "now", "not_added", None),
        (110, "thoda kesar bhi daal do", "ingredient", "saffron", "now", "added", None),
    ]
    words, mentions = [], []
    for n, (t, text, kind, name, tense, polarity, heard) in enumerate(speech):
        first = len(words)
        words += [Word(i=first + k, text=w, start=t + k * 0.45, end=t + k * 0.45 + 0.4, confidence=0.95)
                  for k, w in enumerate(text.split())]
        if kind:
            mentions.append(Mention(id=f"m{n}", kind=kind, first_word=first, last_word=len(words) - 1, start=t,
                                    end=words[-1].end, quote=text, ingredient=name, tense=tense, polarity=polarity,
                                    **{"gloss" if isinstance(heard, str) else "heard": heard},
                                    takes_back="cinnamon" if name == "cardamom" else None))
    marks = [next(w.i for w in words if w.start >= t) for t in (0, 20, 44, 66, 88)]
    titles = ["Melt the ghee", "Fry the carrot", "Simmer in milk", "Sweeten it", "Finish with nuts and ghee"]
    doings = [Doing(title=name, text="", start=words[a].start, end=words[b - 1].end, words=(a, b - 1), film=(f, g), heat=heat,
                    look_for=look, foods=foods, times=[m.id for m in mentions if m.kind == "duration" and a <= m.first_word < b])
              for name, a, b, heat, look, (f, g), foods in zip(
                  titles, marks, [*marks[1:], len(words)], ["low heat", None, None, None, None],
                  [None, "The colour turns deep.", None, None, None],
                  [next((m.first_word, m.last_word) for m in mentions if m.id == ref) for ref in ("m2", "m4", "m8", "m10", "m14")],
                  [[("m2", "e1")], [("m4", "e2")], [("m8", "e5"), (None, "e6")], [("m10", "e7"), ("m13", "e8")],
                   [("m14", "e9"), ("m15", "e11"), ("m17", None)]])]

    def event(n, kind, start, end, name=None, look="", confidence=0.95, by=("reading", "scan")):
        return Event(id=f"e{n}", kind=kind, start=start, end=end, ingredient=name, look=look, confidence=confidence,
                     frames=[start, end], detectors=sorted(by))

    events = [
        event(1, "add", 9, 11, "ghee"), event(2, "add", 21, 29, "carrot"), event(3, "stir", 30, 40),
        event(4, "state_change", 36, 41, "carrot", "deeper orange"), event(5, "add", 45, 48, "milk"),
        event(6, "add", 60, 62, "milk"), event(7, "add", 68, 70, "sugar"), event(8, "add", 81, 82, "cardamom", confidence=0.85, by=("reading", "close")),
        event(9, "add", 89, 90, "ghee"), event(10, "add", 74, 75, None, "pale powder", 0.7, ("scan",)),
        event(11, "add", 97, 98, "cashew"), event(12, "add", 100, 101, "raisin", "small and dark", 0.55, ("reading",)),
    ]
    events[7].mention_id = "m13"  # the closer look was for her words about cardamom
    items = reconcile(mentions, events)
    for i in items:
        if i.name == "carrot":
            i.quantity = Quantity(source="seen", low=3, high=4, unit="cup")
            i.evidence_frames, i.scale_reference = [21.0, 25.0, 29.0], "brass bowl"
        if i.name == "cardamom":
            i.typical = Typical(item_id=i.id, low=0.25, high=0.5, unit="tsp")
    plans = audit.plan_steps(doings, words, mentions, events, items, SECONDS, SECONDS - 0.5)
    by = {(i.name, round(i.start)): i.id for i in items}
    times = plans[1].time_ids[0]
    text = [
        f"Melt {{item:{by['ghee', 9]}}} in a heavy pan.",
        f"Add {{item:{by['carrot', 21]}}} and stir for {{time:{times}}}.",
        f"Pour in {{item:{by['milk', 45]}}}, then {{item:{by['milk', 60]}}}, and let it thicken.",
        f"Stir in {{item:{by['sugar', 68]}}} and {{item:{by['cardamom', 81]}}}.",
        f"Finish with {{item:{by['ghee', 89]}}}, {{item:{by['cashew', 97]}}} and {{item:{by['saffron', 110]}}}.",
    ]
    raw = RawRecipe(steps=[{"id": p.id, "text": t, "look_for": p.look_for} for p, t in zip(plans, text)])
    assert not audit.audit(raw, plans), audit.audit(raw, plans)
    asks, names = questions.build(items, events, LAID), {i.id: i.name for i in items}
    return audit.enforce(Timeline(
        title=TITLE, duration=SECONDS, mode="full", words=words, mentions=mentions, events=events, items=items,
        silences=[(6, 7.4), (14, 19), (54, 59)], steps=audit.written(raw, plans),
        questions=asks, her_language="hi-IN",
        asked={q.id: Asked(english=q.prompt, hers=HERS[q.kind, names[q.item_id]]) for q in asks if (q.kind, names[q.item_id]) in HERS},
        laid=LAID, tools=["heavy pan", "wooden spoon"], help=HELP,
        coverage=Coverage(partial=True, gaps=[Gap(start=51, end=58, reason="Too dark to see.")])))


def story() -> Story:
    made = build(timeline())
    made.read_only = "This is a sample. Upload a recording to answer questions and make changes."
    return made


if __name__ == "__main__":  # rewrites the web app's sample: python -m andaaz.sample ../web/src/lib/fixture.json
    import pathlib
    import sys

    pathlib.Path(sys.argv[1]).write_text(story().model_dump_json(indent=1) + "\n", encoding="utf-8", newline="\n")
