"""Reads amounts out of spoken words. If code cannot read it, it does not count as heard."""
import re
import unicodedata
from fractions import Fraction

from ..contracts import Quantity


# Spellings differ in nuktas, nasal marks, invisible joiners and Malayalam's final consonants; compare without them.
_SAME = str.maketrans({**dict.fromkeys("\u093c\u09bc\u0a3c\u0a71\u200b\u200c\u200d"), "\u0901": "\u0902", "\u0a02": "\u0a70",
                       **{chr(0x0D7A + n): f"{c}\u0d4d" for n, c in enumerate("\u0d23\u0d28\u0d30\u0d32\u0d33\u0d15")}})


def _norm(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).replace("\u2044", "/").lower()
    return unicodedata.normalize("NFC", text).translate(_SAME).replace("അരക്കപ്പ്", "അര കപ്പ്")  # half-cup, in one word


def _table(rows: dict) -> dict:
    return {_norm(word): value for value, words in rows.items() for word in words.split()}


# One line per language family: English, Hindi and Marathi, Bengali, Gujarati, Punjabi, Tamil, Telugu, Kannada, Malayalam.
ONES = _table({
    1: "one ek एक वन ओने এক એક ਇੱਕ ਇਕ ஒரு ஒன்று ஒண்ணு ఒక ఒకటి ಒಂದು ഒരു ഒന്ന്",
    2: "two do दो दोन टू দুই দু দুটো બે ਦੋ இரண்டு ரெண்டு రెండు ಎರಡು രണ്ട് രണ്ടു",
    3: "three teen तीन थ्री তিন ત્રણ ਤਿੰਨ மூன்று மூணு మూడు ಮೂರು മൂന്ന് മൂന്നു",
    4: "four char chaar चार फोर চার ચાર ਚਾਰ நான்கு நாலு నాలుగు ನಾಲ್ಕು നാല് നാലു",
    5: "five panch paanch पांच पाँच पाच फाइव পাঁচ પાંચ ਪੰਜ ஐந்து அஞ்சு ఐదు అయిదు ಐದು അഞ്ച് അഞ്ചു",
    6: "six chhe chhah chah छह छः छे सहा सिक्स ছয় છ ਛੇ ஆறு ఆరు ಆರು ആറ് ആറു",
    7: "seven saat सात सेवन সাত સાત ਸੱਤ ஏழு ఏడు ಏಳು ഏഴ് ഏഴു",
    8: "eight aath आठ एट আট આઠ ਅੱਠ எட்டு ఎనిమిది ಎಂಟು എട്ട് എട്ടു",
    9: "nine nau नौ नऊ नाइन নয় નવ ਨੌਂ ਨੌ ஒன்பது తొమ్మిది ಒಂಬತ್ತು ഒമ്പത് ഒൻപത്",
    10: "ten das दस दहा टेन দশ દસ ਦਸ பத்து పది ಹತ್ತು പത്ത് പത്തു",
    11: "eleven gyarah ग्यारह", 12: "twelve barah बारह बारा বারো બાર ਬਾਰਾਂ பன்னிரண்டு పన్నెండు ಹನ್ನೆರಡು പന്ത്രണ്ട്",
    15: "fifteen pandrah पंद्रह पन्द्रह पंधरा পনেরো પંદર ਪੰਦਰਾਂ பதினைந்து పదిహేను ಹದಿನೈದು പതിനഞ്ച്",
    20: "twenty bees बीस वीस কুড়ি বিশ વીસ ਵੀਹ இருபது ఇరవై ಇಪ್ಪತ್ತು ഇരുപത്", 25: "pachees पच्चीस पंचवीस পঁচিশ પચ્ચીસ ਪੱਚੀ",
    30: "thirty tees तीस ত্রিশ ત્રીસ ਤੀਹ முப்பது ముప్పై ಮೂವತ್ತು മുപ്പത്", 35: "paintees पैंतीस",
    40: "forty chalis chaalis चालीस चाळीस চল্লিশ ચાલીસ ਚਾਲੀ நாற்பது నలభై ನಲವತ್ತು നാൽപത്", 45: "paintalis पैंतालीस",
    50: "fifty pachas pachaas पचास पन्नास পঞ্চাশ પચાસ ਪੰਜਾਹ ஐம்பது యాభై ಐವತ್ತು അമ്പത്",
    60: "sixty saath साठ ষাট સાઠ ਸੱਠ அறுபது అరవై ಅರವತ್ತು അറുപത്",
    # Hundreds that are one word
    200: "दोनशे দুশো બસો இருநூறு ಇನ್ನೂರು ഇരുന്നൂറ്", 250: "अडीचशे আড়াইশো અઢીસો", 500: "पाचशे পাঁচশো પાંચસો ஐநூறு ఐదొందలు ఐదువందలు ಐನೂರು അഞ്ഞൂറ്",
})
PARTS = _table({
    Fraction(1, 2): "half aadha adha aadhi adhi आधा आधी आधे हाफ अर्धा अर्धी अर्धे আধা আধ অর্ধেক અડધો અડધી અડધું અડધા ਅੱਧਾ ਅੱਧੀ ਅੱਧੇ அரை అర అర్ధ ಅರ್ಧ അര",
    Fraction(1, 4): "quarter paav pav पाव क्वार्टर પા ਪਾਓ ਪਾਈਆ கால் పావు ಕಾಲು കാൽ",
    Fraction(3, 4): "paun pauna पौन पौना पाऊण પોણો પોણા ਪੌਣਾ முக்கால் ముప్పావు ಮುಕ್ಕಾಲು മുക്കാൽ",
    Fraction(3, 2): "dedh डेढ़ दीड দেড় દોઢ ਡੇਢ ஒன்றரை ఒకటిన్నర ಒಂದೂವರೆ ഒന്നര",
    Fraction(5, 2): "dhai adhai ढाई अढ़ाई अडीच আড়াই અઢી ਢਾਈ இரண்டரை రెండున్నర ಎರಡೂವರೆ രണ്ടര",
})
# These change the number after them: sava do = 2.25, saadhe teen = 3.5, paune do = 1.75. Alone, sava cup = 1.25.
SHIFTS = _table({Fraction(1, 4): "sava सवा सव्वा সোয়া સવા ਸਵਾ", Fraction(1, 2): "saadhe sadhe साढ़े साडे সাড়ে સાડા ਸਾਢੇ",
                 Fraction(-1, 4): "paune पौने পৌনে ਪੌਣੇ"})
SCALES = _table({100: "hundred sau सौ शंभर शे একশো শো સો ਸੌ நூறு వంద వందల ನೂರು നൂറ് നൂറു", 1000: "thousand hazar hazaar हज़ार हजार"})
# Kannada says "from three" in one word: ಮೂರರಿಂದ ನಾಲ್ಕು is three to four.
ONES |= _table(dict(enumerate("ಒಂದರಿಂದ ಎರಡರಿಂದ ಮೂರರಿಂದ ನಾಲ್ಕರಿಂದ ಐದರಿಂದ ಆರರಿಂದ ಏಳರಿಂದ ಎಂಟರಿಂದ ಒಂಬತ್ತರಿಂದ ಹತ್ತರಿಂದ".split(), 1)))
UNITS = _table({
    "tsp": "tsp teaspoon teaspoons टीस्पून টিস্পুন ટીસ્પૂન ਟੀਸਪੂਨ டீஸ்பூன் தேக்கரண்டி టీస్పూన్ టీస్పూన్లు ಟೀಸ್ಪೂನ್ ടീസ്പൂൺ",
    "tbsp": "tbsp tablespoon tablespoons टेबलस्पून টেবিলস্পুন ટેબલસ્પૂન ਟੇਬਲਸਪੂਨ டேபிள்ஸ்பூன் மேசைக்கரண்டி టేబుల్స్పూన్ టేబుల్స్పూన్లు ಟೇಬಲ್ಸ್ಪೂನ್ ടേബിൾസ്പൂൺ",
    "spoon": "spoon spoons chammach chamach chamcha चम्मच चमच चमचा चमचे चमच्या स्पून স্পুন চামচ ચમચી ચમચા ચમચો સ્પૂન ਚਮਚ ਚਮਚਾ ਚਮਚੇ ਚੱਮਚ ਸਪੂਨ "
             "ஸ்பூன் ஸ்பூன்கள் స్పూన్ స్పూన్లు స్పూన్ల చెంచా చెంచాలు చెంచాల ಚಮಚ ಚಮಚಗಳು ಸ್ಪೂನ್ സ്പൂൺ",
    "cup": "cup cups कप কাপ કપ ਕੱਪ கப் కప్ కప్పు కప్పులు కప్పుల ಕಪ್ ಕಪ್ಪು കപ്പ്",
    "katori": "katori katoris katoriyan bowl bowls कटोरी कटोरियां वाटी वाट्या বাটি কাটোরি વાટકી વાડકી ਕਟੋਰੀ ਕੌਲੀ கிண்ணம் గిన్నె గిన్నెలు ಬಟ್ಟಲು",
    "glass": "glass glasses गिलास ग्लास গ্লাস ગ્લાસ ਗਲਾਸ டம்ளர் கிளாஸ் గ్లాస్ గ్లాసు గ్లాసులు ಲೋಟ ಗ್ಲಾಸ್ ഗ്ലാസ്",
    "g": "g gm gms gram grams ग्राम ग्रॅम গ্রাম ગ્રામ ਗ੍ਰਾਮ கிராம் గ్రాము గ్రాములు గ్రాముల ಗ್ರಾಂ ಗ್ರಾಮ್ ഗ്രാം",
    "kg": "kg kgs kilo kilos kilogram kilograms किलो किलोग्राम केजी কেজি কিলো કિલો કિલોગ્રામ ਕਿਲੋ கிலோ కిలో కిలోలు కేజీ ಕೆಜಿ ಕಿಲೋ കിലോ",
    "ml": "ml millilitre millilitres milliliter milliliters मिली मिलीलीटर मिलिलिटर एमएल মিলি મિલી ਮਿਲੀ மில்லி మిల్లీ ಮಿಲಿ മില്ലി",
    "litre": "l litre litres liter liters लीटर लिटर লিটার લિટર લીટર ਲੀਟਰ லிட்டர் లీటర్ లీటరు లీటర్లు ಲೀಟರ್ ലിറ്റർ",
    "pinch": "pinch pinches chutki चुटकी चिमूट चिमूटभर চিমটি ચપટી ਚੁਟਕੀ சிட்டிகை చిటికెడు ಚಿಟಿಕೆ നുള്ള്",
    "handful": "handful handfuls mutthi मुट्ठी मूठ मूठभर মুঠো મુઠ્ઠી ਮੁੱਠੀ கைப்பிடி గుప్పెడు ಹಿಡಿ പിടി",
    "packet": "packet packets पैकेट पॅकेट প্যাকেট પેકેટ ਪੈਕੇਟ பாக்கெட் ప్యాకెట్ ಪ್ಯಾಕೆಟ್ പാക്കറ്റ്",
    "pieces": "piece pieces tukde टुकड़े",
    "min": "min mins minute minutes मिनट मिनिट मिनिटे मिनिटं মিনিট મિનિટ ਮਿੰਟ நிமிடம் நிமிடங்கள் நிமிஷம் నిమిషం నిమిషాలు నిమిషాల ನಿಮಿಷ ನಿಮಿಷಗಳು മിനിറ്റ് മിനുട്ട്",
    "sec": "sec secs second seconds सेकंड सेकेंड সেকেন্ড સેકન્ડ ਸਕਿੰਟ வினாடி సెకండ్ సెకన్లు ಸೆಕೆಂಡ್ സെക്കൻഡ്",
    "hr": "hr hrs hour hours ghanta ghante घंटा घंटे तास ঘণ্টা ঘন্টা કલાક ਘੰਟਾ ਘੰਟੇ மணிநேரம் గంట గంటలు ಗಂಟೆ മണിക്കൂർ",
})
# The word before "spoon" says which spoon.
SIZES = _table({
    "tbsp": "table badi bada bade big large बड़ी बड़ा बड़े टेबल मोठा मोठे मोठी বড় টেবিল મોટી મોટા મોટો ટેબલ ਵੱਡਾ ਵੱਡੇ ਵੱਡੀ ਟੇਬਲ பெரிய டேபிள் పెద్ద టేబుల్ ದೊಡ್ಡ ಟೇಬಲ್ വലിയ ടേബിൾ",
    "tsp": "tea chhoti choti chhota small छोटी छोटा छोटे टी लहान ছোট ছোটো চা টি નાની નાનો નાના ટી ਛੋਟਾ ਛੋਟੇ ਛੋਟੀ ਟੀ சின்ன சிறிய டீ చిన్న టీ ಸಣ್ಣ ಚಿಕ್ಕ ಟೀ ചെറിയ ടീ"})
OVER = _table({4: "fourth fourths quarter quarters फोर्थ फ़ोर्थ क्वार्टर", 3: "third thirds थर्ड", 8: "eighth eighths"})
JOINERS = {_norm(w) for w in "a an the of ka ki ke का की के se से to or ya या and aur ते থেকে થી ਤੋਂ முதல் నుంచి నుండి മുതൽ".split()}
AND = {_norm(w) for w in "and aur और".split()}
# "One" in these languages is also "a", so it only counts with a unit: "ஒரு கப்" is one cup, "ஒரு வெங்காயம்" may be any onion.
ARTICLES = {_norm(w) for w in "ஒரு ఒక ಒಂದು ഒരു".split()}
TIME_UNITS = {"min", "sec", "hr"}
VERB_STEMS = {_norm(w) for w in "daal dal dall kar mila de rakh chala bana डाल कर मिला दे रख चला बना ਪਾ ਕਰ ਰੱਖ".split()}
# Vowel signs are not letters to Python, so a word is letters and the signs of every Indian script.
_SIGNS = "".join(chr(n) for n in range(0x0900, 0x0D80) if unicodedata.category(chr(n)).startswith("M"))
TOKEN = re.compile(rf"\d+(?:\.\d+)?(?:/\d+)?|(?:[^\W\d_]|[{_SIGNS}])+|-")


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
        if shift != Fraction(1, 2) and toks[i] in UNITS:  # sava cup is 1.25 cups
            return 1 + shift, i
    value = _digits(toks[i])
    if value is None and i + 1 < len(toks) and toks[i + 1] in OVER and toks[i] in ONES:  # one fourth, three quarters
        return Fraction(ONES[toks[i]], OVER[toks[i + 1]]) + (shift or 0), i + 2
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
        rest = ONES.get(toks[i]) if i < len(toks) else None
        if rest and rest < scale and not (i + 1 < len(toks) and toks[i + 1] in SCALES):  # do sau pachas is 250
            value, i = value + rest, i + 1
    elif i + 1 < len(toks) and toks[i] in AND:  # one and a half
        j = i + 1 + (toks[i + 1] == "a")
        part = PARTS.get(toks[j]) if j < len(toks) else None
        if part and part < 1 and value.denominator == 1:
            value, i = value + part, j + 1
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
        if again and k == j and low == 1 and again[0] >= 3:  # "ek paanch kilo", "ondu aidu kg": about five, not one to five
            (low, j), high = again, again[0]
        elif again and again[0] > low:  # "do teen chammach", "2-3 cups", "5 se 7 minute"
            high, j = again
            scale = SCALES.get(toks[j - 1])
            if scale and low < 10 and not set(toks[i:k]) & set(SCALES):  # "do teen sau" is 200 to 300
                low *= scale
        size = None
        while j < len(toks) and (toks[j] in SIZES or toks[j] in JOINERS):
            size = SIZES.get(toks[j], size)
            j += 1
        unit = UNITS.get(toks[j]) if j < len(toks) else None
        if unit:
            j += 1
            if unit == "spoon" and size:
                unit = size
        if unit is None and toks[i] in ARTICLES:
            i += 1
            continue
        found.append((low, high, unit))
        i = max(j, i + 1)
    if not found:
        alone = [UNITS[t] for t in toks if UNITS.get(t) in ("pinch", "handful")]  # "chutki bhar" is one pinch
        found = [(Fraction(1), Fraction(1), alone[0])] if len(alone) == 1 else []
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


CONJUNCTIONS = frozenset(_norm(w) for w in "and plus aur और व एवं तथा आणि আর এবং અને ਅਤੇ ਤੇ மற்றும் మరియు ಮತ್ತು ഉം".split())


def joined(text: str) -> bool:
    """True if the words hold an "and", so what is before it belongs to something else."""
    return any(t in CONJUNCTIONS for t in _tokens(text))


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


def figures(text: str, *, spoken: bool = False) -> set[Fraction]:
    """The numbers a text states. In writing, "one" and "a half" only count in front of a unit; in speech every one does."""
    toks, i, out = _tokens(text), 0, set()
    while i < len(toks):
        got = _number(toks, i)
        if got is None:
            i += 1
            continue
        value, j = got
        rest = [t for t in toks[j:j + 4] if t not in JOINERS and t not in SIZES]
        if spoken or toks[i][0].isdigit() or rest and rest[0] in UNITS:
            out.add(value)
        i = j
    return out


def is_number(word: str) -> bool:
    """True if this one word is, or holds, a number."""
    return any(t[0].isdigit() or t in ONES or t in PARTS or t in SHIFTS or t in SCALES for t in _tokens(word))


# Roughly, in millilitres or grams. Only good enough to notice an amount that can't be right.
SIZE = {"tsp": 5, "spoon": 10, "tbsp": 15, "cup": 240, "katori": 150, "glass": 250, "ml": 1, "litre": 1000, "g": 1, "kg": 1000,
        "pinch": 0.5, "handful": 40}


def times_usual(q: Quantity, high: float, unit: str) -> float | None:
    """How many times the most a recipe would use. None if the two can't be compared."""
    if q.unit == unit:
        return q.low / high
    return q.low * SIZE[q.unit] / (high * SIZE[unit]) if q.unit in SIZE and unit in SIZE else None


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


PLURALS = {"cup": "cups", "pinch": "pinches", "packet": "packets", "spoon": "spoons", "katori": "katoris", "glass": "glasses", "handful": "handfuls"}


def show(q: Quantity) -> str:
    if q.unit == "hr" and q.high < 1:  # a quarter of an hour is 15 min
        q = q.model_copy(update={"low": round(q.low * 60), "high": round(q.high * 60), "unit": "min"})
    low, high = _plain(q.low, q.unit), _plain(q.high, q.unit)
    unit = PLURALS.get(q.unit, q.unit) if q.high > 1 else q.unit  # the same words as web/src/lib/story.ts
    return f"{low if low == high else f'{low}–{high}'} {unit}"
