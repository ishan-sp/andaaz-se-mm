"""A made-up kitchen with every kind of ambiguity, for trying the app without a real recording."""
from .contracts import Quantity, StepSpan, Word
from .engine import audit, questions
from .engine.contracts import Coverage, Event, Gap, Mention, RawRecipe, Timeline, Typical
from .engine.reconcile import reconcile
from .engine.story import Story, build

TITLE = "Gajar ka halwa (sample data)"
SECONDS = 120


def _said(low, unit, high=None):
    return Quantity(source="heard", low=low, high=low if high is None else high, unit=unit)


def timeline() -> Timeline:
    # (time, words, kind, ingredient, tense, polarity, amount)
    speech = [
        (2, "aaj gajar ka halwa banayenge", None, None, None, None, None),
        (8, "do chammach ghee", "ingredient", "ghee", "now", "added", _said(2, "tbsp")),
        (20, "gajar daal do", "ingredient", "carrot", "now", "added", None),
        (30, "paanch minute bhuno", "duration", None, "now", "added", _said(5, "min")),
        (34, "jab tak rang gehra na ho jaye", "doneness", None, "now", "added", None),
        (44, "ek litre doodh", "ingredient", "milk", "now", "added", _said(1, "litre")),
        (66, "aadha cup cheeni", "ingredient", "sugar", "now", "added", _said(0.5, "cup")),
        (69, "nahi paun cup cheeni", "ingredient", "sugar", "now", "added", _said(0.75, "cup")),
        (80, "thoda sa elaichi", "ingredient", "cardamom", "now", "added", None),
        (88, "ek chammach ghee aur", "ingredient", "ghee", "now", "added", _said(1, "tbsp")),
        (96, "kaju chaho to daalo", "ingredient", "cashew", "now", "optional", None),
        (104, "namak mat daalna", "ingredient", "salt", "now", "not_added", None),
        (110, "thoda kesar bhi daal do", "ingredient", "saffron", "now", "added", None),
    ]
    words, mentions, spans = [], [], []
    for n, (t, text, kind, name, tense, polarity, heard) in enumerate(speech):
        first = len(words)
        words += [Word(i=first + k, text=w, start=t + k * 0.45, end=t + k * 0.45 + 0.4, confidence=0.95)
                  for k, w in enumerate(text.split())]
        if kind:
            mentions.append(Mention(id=f"m{n}", kind=kind, first_word=first, last_word=len(words) - 1, start=t,
                                    end=words[-1].end, quote=text, ingredient=name, tense=tense, polarity=polarity,
                                    heard=heard))
    marks = [next(w.i for w in words if w.start >= t) for t in (0, 20, 44, 66, 88)]
    spans = [StepSpan(id="x", first_word=a, last_word=b - 1) for a, b in zip(marks, [*marks[1:], len(words)])]

    def event(n, kind, start, end, name=None, look="", confidence=0.95):
        return Event(id=f"e{n}", kind=kind, start=start, end=end, ingredient=name, look=look, confidence=confidence,
                     frames=[start, end])

    events = [
        event(1, "add", 9, 11, "ghee"), event(2, "add", 21, 29, "carrot"), event(3, "stir", 30, 40),
        event(4, "state_change", 36, 41, "carrot", "deeper orange"), event(5, "add", 45, 48, "milk"),
        event(6, "add", 60, 62, "milk"), event(7, "add", 68, 70, "sugar"), event(8, "add", 81, 82, "cardamom"),
        event(9, "add", 89, 90, "ghee"), event(10, "add", 74, 75, None, "pale powder", 0.7),
        event(11, "add", 97, 98, "cashew"), event(12, "add", 100, 101, "raisin", "small and dark", 0.55),
    ]
    items = reconcile(mentions, events)
    for i in items:
        if i.name == "carrot":
            i.quantity = Quantity(source="seen", low=3, high=4, unit="cup")
            i.evidence_frames, i.scale_reference = [21.0, 25.0, 29.0], "steel bowl"
        if i.name == "cardamom":
            i.typical = Typical(item_id=i.id, low=0.25, high=0.5, unit="tsp")
    plans = audit.plan_steps(spans, words, mentions, events, items, SECONDS, SECONDS - 0.5)
    by = {(i.name, round(i.start)): i.id for i in items}
    times = plans[1].time_ids[0]
    text = [
        f"Melt {{item:{by['ghee', 9]}}} in a heavy pan.",
        f"Add {{item:{by['carrot', 21]}}} and stir for {{time:{times}}}.",
        f"Pour in {{item:{by['milk', 45]}}}, then {{item:{by['milk', 60]}}}, and let it thicken.",
        f"Stir in {{item:{by['sugar', 68]}}} and {{item:{by['cardamom', 81]}}}.",
        f"Finish with {{item:{by['ghee', 89]}}}, {{item:{by['cashew', 97]}}} and {{item:{by['saffron', 110]}}}.",
    ]
    look = [None, "The colour turns deep.", None, None, None]
    raw = RawRecipe(steps=[{"id": p.id, "text": t, "look_for": c} for p, t, c in zip(plans, text, look)])
    assert not audit.audit(raw, plans), audit.audit(raw, plans)
    return audit.enforce(Timeline(
        title=TITLE, duration=SECONDS, mode="full", words=words, mentions=mentions, events=events, items=items,
        silences=[(4.6, 7.4), (12, 19), (50, 59)], steps=audit.written(raw, plans),
        questions=questions.build(items, events),
        coverage=Coverage(partial=True, gaps=[Gap(start=51, end=58, reason="Too dark to see.")])))


def story() -> Story:
    made = build(timeline())
    made.read_only = "This is a sample. Upload a recording to answer questions and make changes."
    return made


if __name__ == "__main__":  # rewrites the web app's sample: python -m andaaz.sample ../web/src/lib/fixture.json
    import pathlib
    import sys

    pathlib.Path(sys.argv[1]).write_text(story().model_dump_json(indent=1) + "\n", encoding="utf-8", newline="\n")
