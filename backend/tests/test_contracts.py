from pathlib import Path

import pytest

from andaaz.contracts import Quantity, Recipe


def test_unknown_cannot_carry_a_number():
    with pytest.raises(ValueError, match="unknown quantity cannot have numbers"):
        Quantity(source="unknown", low=1, high=2, unit="tsp")


def test_range_must_be_ordered():
    with pytest.raises(ValueError, match="low exceeds high"):
        Quantity(source="heard", low=3, high=1, unit="tsp")


def test_known_quantity_needs_a_unit():
    with pytest.raises(ValueError, match="known quantity needs low, high and unit"):
        Quantity(source="seen", low=1, high=2)


def test_web_fixture_covers_all_trust_labels():
    root = Path(__file__).resolve().parents[2]
    recipe = Recipe.model_validate_json((root / "web/src/lib/fixture.json").read_text())

    assert {item.quantity.source for item in recipe.ingredients} == {
        "heard",
        "seen",
        "confirmed",
        "unknown",
    }
