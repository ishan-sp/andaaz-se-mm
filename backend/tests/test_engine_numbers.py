import json
from pathlib import Path

import pytest

from andaaz.transcript import LANGUAGES
from andaaz.engine.numbers import has_number, parse_amount, show


@pytest.mark.parametrize("text,low,high,unit", [
    ("do chammach", 2, 2, "spoon"), ("do badi chammach", 2, 2, "tbsp"), ("दो चम्मच", 2, 2, "spoon"),
    ("एक छोटी चम्मच", 1, 1, "tsp"), ("आधा कप", 0.5, 0.5, "cup"), ("aadha kilo", 0.5, 0.5, "kg"),
    ("dhai sau gram", 250, 250, "g"), ("ढाई सौ ग्राम", 250, 250, "g"), ("dedh cup", 1.5, 1.5, "cup"),
    ("डेढ़ कप", 1.5, 1.5, "cup"), ("sava do litre", 2.25, 2.25, "litre"), ("saadhe teen cup", 3.5, 3.5, "cup"),
    ("साढ़े तीन कप", 3.5, 3.5, "cup"), ("paune do cup", 1.75, 1.75, "cup"), ("saadhe teen sau gram", 350, 350, "g"),
    ("do teen chammach", 2, 3, "spoon"), ("2-3 cups", 2, 3, "cup"), ("paanch se saat minute", 5, 7, "min"),
    ("5 मिनट,", 5, 5, "min"), ("५ मिनट", 5, 5, "min"), ("1/2 cup", 0.5, 0.5, "cup"), ("½ cup", 0.5, 0.5, "cup"),
    ("1½ cups", 1.5, 1.5, "cup"), ("1 1/2 cups", 1.5, 1.5, "cup"), ("500 gram", 500, 500, "g"),
    ("ek kilo", 1, 1, "kg"), ("half a cup", 0.5, 0.5, "cup"), ("௨ cup", 2, 2, "cup"), ("teen pyaaz", 3, 3, "pieces"),
])
def test_reads_spoken_amounts(text, low, high, unit):
    q = parse_amount(text)
    assert q and (q.low, q.high, q.unit, q.source) == (low, high, unit, "heard")


@pytest.mark.parametrize("file", ["spoken.json", "heldout.json"])
def test_reads_amounts_in_every_language_we_offer(file):
    rows = json.loads((Path(__file__).parents[2] / "evals" / file).read_text(encoding="utf-8"))
    assert set(rows) - {"about"} >= LANGUAGES - {"en-IN"}
    for language, phrases in rows.items():
        for text, low, high, unit in phrases if language != "about" else []:
            q = parse_amount(text)
            same = {("kg", "g"): 1000}.get((q and q.unit, unit), 1)
            assert q and (q.low * same, q.high * same) == (low, high) and (same != 1 or q.unit == unit), (language, text, q)


@pytest.mark.parametrize("text,low,high,unit", [
    ("do sau pachas gram", 250, 250, "g"), ("sau do sau gram", 100, 200, "g"), ("do teen sau gram", 200, 300, "g"),
    ("two and half cups", 2.5, 2.5, "cup"), ("sava do litre", 2.25, 2.25, "litre"), ("chutki bhar", 1, 1, "pinch"),
    ("ek packet", 1, 1, "packet")])
def test_reads_the_harder_ways_to_say_it(text, low, high, unit):
    q = parse_amount(text)
    assert q and (q.low, q.high, q.unit) == (low, high, unit)


def test_a_word_that_also_means_a_is_not_a_number_alone():
    assert parse_amount("ஒரு வெங்காயம்") is None and parse_amount("ஒரு கப்").unit == "cup"


@pytest.mark.parametrize("text", ["thoda sa", "थोड़ा सा", "", "bahut saara", "itna", "do cup teen katori", "0 cup"])
def test_refuses_what_it_cannot_read_as_one_amount(text):
    assert parse_amount(text) is None


def test_do_after_a_verb_means_put_not_two():
    assert parse_amount("do", before="daal") is None
    assert parse_amount("दो", before="डाल") is None
    assert parse_amount("do", before="bas").low == 2


@pytest.mark.parametrize("text", ["Add 2 spoons", "Add two spoons", "half a cup", "cook for ५ minutes", "¼ tsp",
                                  "a couple of minutes", "ek chammach"])
def test_finds_smuggled_numbers(text):
    assert has_number(text)


@pytest.mark.parametrize("text", ["Add the ghee.", "Push the carrots to one side.", "Stir until dark.", "One by one"])
def test_leaves_ordinary_text_alone(text):
    assert not has_number(text)


def test_show():
    assert show(parse_amount("2-3 cups")) == "2–3 cups" and show(parse_amount("1.5 kg")) == "1.5 kg"
