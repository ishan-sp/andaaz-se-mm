"""Shared types. web/src/lib/types.ts mirrors these: change both together."""
from typing import Literal

from pydantic import BaseModel, Field, model_validator

Source = Literal["heard", "seen", "confirmed", "unknown"]
CueKind = Literal["vague_quantity", "gesture", "doneness", "spoken_quantity"]


class Word(BaseModel):
    i: int
    text: str
    start: float
    end: float
    confidence: float
    language: str | None = None


class Cue(BaseModel):
    id: str
    kind: CueKind
    first_word: int
    last_word: int
    ingredient: str | None = None


class StepSpan(BaseModel):
    id: str
    first_word: int
    last_word: int


class Spotted(BaseModel):
    steps: list[StepSpan]
    cues: list[Cue]


class Quantity(BaseModel):
    source: Source
    low: float | None = None
    high: float | None = None
    unit: str | None = None

    @model_validator(mode="after")
    def check(self):
        if self.source == "unknown":
            if self.low is not None or self.high is not None:
                raise ValueError("unknown quantity cannot have numbers")
        elif self.low is None or self.high is None or not self.unit:
            raise ValueError("known quantity needs low, high and unit")
        elif self.low > self.high:
            raise ValueError("low exceeds high")
        return self


class Reading(BaseModel):
    """GestureReader output for one cue."""

    cue_id: str
    quantity: Quantity
    confidence: float = Field(ge=0, le=1)
    observation: str
    frame_times: list[float]


class Ingredient(BaseModel):
    name: str
    quantity: Quantity
    cue_id: str | None = None
    typical: str | None = None  # a usual amount for this dish, not from this video


class Step(BaseModel):
    id: str
    instruction: str
    look_for: str | None = None
    start: float
    end: float
    reference_frame: float | None = None
    cue_ids: list[str] = []


class Question(BaseModel):
    id: str
    cue_id: str
    prompt: str
    start: float
    end: float


class Recipe(BaseModel):
    title: str
    ingredients: list[Ingredient]
    steps: list[Step]
    questions: list[Question] = []
