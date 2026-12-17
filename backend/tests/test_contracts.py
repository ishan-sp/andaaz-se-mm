import json
from pathlib import Path

import pytest

from andaaz.contracts import Quantity, Recipe

FIXTURE = Path(__file__).parents[2] / "web" / "src" / "lib" / "fixture.json"


def test_unknown_cannot_carry_a_number():
    with pytest.raises(ValueError):
        Quantity(source="unknown", low=1, high=2, unit="tsp")


def test_known_quantity_needs_numbers_and_unit():
    with pytest.raises(ValueError):
        Quantity(source="seen", low=1, high=2)


def test_range_must_be_ordered():
    with pytest.raises(ValueError):
        Quantity(source="heard", low=3, high=1, unit="tsp")


def test_web_fixture_matches_contract_and_covers_every_source():
    recipe = Recipe.model_validate(json.loads(FIXTURE.read_text(encoding="utf-8")))
    assert {i.quantity.source for i in recipe.ingredients} == {"heard", "seen", "confirmed", "unknown"}
    assert len(recipe.steps) == 3
    assert len(recipe.questions) == 1
