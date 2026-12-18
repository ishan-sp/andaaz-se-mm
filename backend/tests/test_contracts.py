import pytest

from andaaz.contracts import Quantity


def test_unknown_cannot_carry_a_number():
    with pytest.raises(ValueError):
        Quantity(source="unknown", low=1, high=2, unit="tsp")


def test_known_quantity_needs_numbers_and_unit():
    with pytest.raises(ValueError):
        Quantity(source="seen", low=1, high=2)


def test_range_must_be_ordered():
    with pytest.raises(ValueError):
        Quantity(source="heard", low=3, high=1, unit="tsp")
