from andaaz.contracts import Cue, Ingredient, Quantity, Reading, Recipe
from andaaz.verify import strip_unsupported, violations


def recipe(quantity, cue_id=None):
    return Recipe(title="Halwa", steps=[], ingredients=[Ingredient(name="ghee", quantity=quantity, cue_id=cue_id)])


SEEN = Quantity(source="seen", low=1, high=2, unit="tbsp")
CUE = Cue(id="c1", kind="vague_quantity", first_word=0, last_word=1)
READING = Reading(cue_id="c1", quantity=SEEN, confidence=0.8, observation="spoon", frame_times=[1.0])


def test_invented_number_is_caught_and_removed():
    r = recipe(SEEN)
    assert violations(r, [], [])
    assert strip_unsupported(r, [], []).ingredients[0].quantity.source == "unknown"


def test_seen_quantity_must_equal_the_reading():
    assert violations(recipe(SEEN, "c1"), [CUE], [READING]) == []
    changed = Quantity(source="seen", low=4, high=5, unit="tbsp")
    assert violations(recipe(changed, "c1"), [CUE], [READING])


def test_composer_cannot_claim_confirmed():
    confirmed = Quantity(source="confirmed", low=1, high=1, unit="tsp")
    assert violations(recipe(confirmed, "c1"), [CUE], [READING])
