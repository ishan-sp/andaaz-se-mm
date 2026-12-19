"""Reads amounts out of spoken words. If code cannot read it, it does not count as heard."""
import re
import unicodedata
from fractions import Fraction

from ..contracts import Quantity


def _norm(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).replace("\u2044", "/").lower()
    # Spellings differ in nukta and nasal marks; compare without them.
    return unicodedata.normalize("NFC", text).replace("\u093c", "").replace("\u0901", "\u0902")


def _table(rows: dict) -> dict:
    return {_norm(word): value for value, words in rows.items() for word in words.split()}


ONES = _table({
    1: "one ek एक", 2: "two do दो", 3: "three teen तीन", 4: "four char chaar चार",
    5: "five panch paanch पांच पाँच", 6: "six chhe chhah chah छह छः छे", 7: "seven saat सात", 8: "eight aath आठ",
    9: "nine nau नौ", 10: "ten das दस", 11: "eleven gyarah ग्यारह", 12: "twelve barah बारह",
    15: "fifteen pandrah पंद्रह पन्द्रह", 20: "twenty bees बीस", 25: "pachees पच्चीस", 30: "thirty tees तीस",
    35: "paintees पैंतीस", 40: "forty chalis chaalis चालीस", 45: "paintalis पैंतालीस", 50: "fifty pachas pachaas पचास",
    60: "sixty saath साठ",
})
PARTS = _table({
    Fraction(1, 2): "half aadha adha aadhi adhi आधा आधी आधे", Fraction(1, 4): "quarter paav pav पाव",
    Fraction(3, 2): "dedh डेढ़", Fraction(5, 2): "dhai adhai ढाई अढ़ाई",
})
# These change the number after them: sava do = 2.25, saadhe teen = 3.5, paune do = 1.75.
SHIFTS = _table({Fraction(1, 4): "sava सवा", Fraction(1, 2): "saadhe sadhe साढ़े", Fraction(-1, 4): "paune पौने"})
SCALES = _table({100: "hundred sau सौ", 1000: "thousand hazar hazaar हज़ार हजार"})
UNITS = _table({
    "tsp": "tsp teaspoon teaspoons", "tbsp": "tbsp tablespoon tablespoons",
    "spoon": "spoon spoons chammach chamach chamcha चम्मच चमच चमचा चमचे", "cup": "cup cups कप",
    "katori": "katori katoris katoriyan bowl bowls कटोरी कटोरियां", "glass": "glass glasses गिलास ग्लास",
    "g": "g gm gms gram grams ग्राम", "kg": "kg kgs kilo kilos kilogram kilograms किलो किलोग्राम",
    "ml": "ml millilitre millilitres milliliter milliliters मिली", "litre": "l litre litres liter liters लीटर",
    "pinch": "pinch pinches chutki चुटकी", "handful": "handful handfuls mutthi मुट्ठी",
    "pieces": "piece pieces tukde टुकड़े", "min": "min mins minute minutes मिनट",
    "sec": "sec secs second seconds सेकंड सेकेंड", "hr": "hr hrs hour hours ghanta ghante घंटा घंटे",
})
SIZES = _table({"tbsp": "badi bada bade big large बड़ी बड़ा बड़े", "tsp": "chhoti choti chhota small छोटी छोटा छोटे"})
JOINERS = {_norm(w) for w in "a an the of ka ki ke का की के se से to or ya या and aur".split()}
TIME_UNITS = {"min", "sec", "hr"}
VERB_STEMS = {_norm(w) for w in "daal dal dall kar mila de rakh chala bana डाल कर मिला दे रख चला बना".split()}
TOKEN = re.compile(r"\d+(?:\.\d+)?(?:/\d+)?|[^\W\d_]+(?:[\u0900-\u0903\u093a-\u094f]+[^\W\d_]*)*|-", re.UNICODE)


def _tokens(text: str) -> list[str]:
    text = re.sub(r"(\d)([\u00bc-\u00be])", r"\1 \2", text)  # 1½ is "1 ½", not 11/2
    text = _norm(text).replace("\u2013", "-").replace("\u2014", "-")
    return TOKEN.findall("".join(str(unicodedata.digit(c)) if c.isdigit() else c for c in text))


def _digits(tok: str) -> Fraction | None:
    if not tok[0].isdigit():
        return None
    try:
        return Fraction(tok)
    except (ValueError, ZeroDivisionError):
        return None


def _number(toks: list[str], i: int) -> tuple[Fraction, int] | None:
    """One number starting at i, and the index after it."""
    shift = SHIFTS.get(toks[i])
    if shift is not None:
        i += 1
        if i >= len(toks):
            return None
    value = _digits(toks[i])
    if value is None:
        value = PARTS.get(toks[i], ONES.get(toks[i]))
    if value is None:
        if toks[i] not in SCALES:
            return None
        value, i = Fraction(1), i - 1  # "sau gram" is one hundred grams
    i += 1
    if i < len(toks) and value.denominator == 1 and "/" in toks[i]:  # 1 1/2
        part = _digits(toks[i])
        if part is not None and part < 1:
            value, i = value + part, i + 1
    if i < len(toks) and toks[i] in SCALES:
        scale = SCALES[toks[i]]
        # sava sau is 125, saadhe teen sau is 350
        value, i = (Fraction(value) + (shift or 0)) * scale, i + 1
        shift = None
    return Fraction(value) + (shift or 0), i


def parse_amount(text: str, *, before: str = "") -> Quantity | None:
    """Exactly one amount, or None. `before` is the word just before it."""
    toks = _tokens(text)
    found: list[tuple[Fraction, Fraction, str | None]] = []
    i = 0
    while i < len(toks):
        got = _number(toks, i)
        if got is None:
            i += 1
            continue
        low, j = got
        high = low
        k = j
        while k < len(toks) and (toks[k] in JOINERS or toks[k] == "-"):
            k += 1
        again = _number(toks, k) if k < len(toks) else None
        if again and again[0] > low:  # "do teen chammach", "2-3 cups", "5 se 7 minute"
            high, j = again
        size = None
        while j < len(toks) and (toks[j] in SIZES or toks[j] in JOINERS):
            size = SIZES.get(toks[j], size)
            j += 1
        unit = UNITS.get(toks[j]) if j < len(toks) else None
        if unit:
            j += 1
            if unit == "spoon" and size:
                unit = size
        found.append((low, high, unit))
        i = max(j, i + 1)
    if len(found) != 1:
        return None
    low, high, unit = found[0]
    if low <= 0:
        return None
    if unit is None:
        # "daal do" means "put it in", not "two".
        if _norm(before).strip(" ,.") in VERB_STEMS or high > 50 or low.denominator != 1:
            return None
        unit = "pieces"
    return Quantity(source="heard", low=float(low), high=float(high), unit=unit)


def has_number(text: str) -> bool:
    """True if the text states an amount: any digit, or a number word followed by a unit."""
    if any(c.isnumeric() for c in text):
        return True
    toks = _tokens(text)
    number = {*ONES, *PARTS, *SHIFTS, *SCALES, "couple", "few", "dozen"}
    for i, tok in enumerate(toks):
        if tok in number:
            rest = [t for t in toks[i + 1:i + 5] if t not in JOINERS and t not in SIZES and t not in number]
            if rest and rest[0] in UNITS:
                return True
    return False


def unit_name(text: str | None) -> str | None:
    toks = [t for t in _tokens(text or "") if t not in JOINERS]
    return UNITS.get(toks[-1]) if toks else None


def count(text: str) -> int | None:
    """The one whole number in "chaar logon ke liye". None if there are none or several."""
    toks, i, found = _tokens(text), 0, []
    while i < len(toks):
        got = _number(toks, i)
        if got:
            found.append(got[0])
        i = got[1] if got else i + 1
    return int(found[0]) if len(found) == 1 and found[0].denominator == 1 and 0 < found[0] <= 100 else None


def _nearest(value: float, unit: str) -> float:
    if unit in ("g", "ml"):
        step = 5 if value < 100 else 10 if value < 250 else 25
    elif unit in ("kg", "litre"):
        step = 0.05 if value < 0.25 else 0.25
    else:
        step = 1 if unit == "pieces" or value >= 5 else 0.25 if value < 1 else 0.5
    return round(max(step, round(value / step) * step), 3)


def kitchen(q: Quantity) -> Quantity:
    """An estimate the way a cook would say it: 1½–2 tsp, not 6.5–10 ml. What she said is never touched."""
    if q.source != "seen":
        return q
    low, high, unit = q.low, q.high, q.unit
    if unit == "ml" and high <= 60:
        unit, size = ("tsp", 5) if high < 15 else ("tbsp", 15)
        low, high = low / size, high / size
    elif unit == "g" and high >= 1000:
        low, high, unit = low / 1000, high / 1000, "kg"
    return Quantity(source="seen", low=_nearest(low, unit), high=_nearest(high, unit), unit=unit)


PARTS_SHOWN = {0.25: "¼", 0.5: "½", 0.75: "¾"}


def _plain(value: float, unit: str) -> str:
    whole, part = int(value), round(value % 1, 3)
    if part in PARTS_SHOWN and unit not in ("g", "kg", "ml", "litre", *TIME_UNITS):
        return f"{whole or ''}{PARTS_SHOWN[part]}"
    return f"{value:g}"


PLURALS = {"cup": "cups", "pinch": "pinches", "piece": "pieces"}


def show(q: Quantity) -> str:
    low, high = _plain(q.low, q.unit), _plain(q.high, q.unit)
    unit = PLURALS.get(q.unit, q.unit) if q.high > 1 else q.unit  # the same words as web/src/lib/story.ts
    return f"{low if low == high else f'{low}–{high}'} {unit}"
