"""The engine's types. Models fill the Raw* shapes; code turns them into the rest."""
from typing import Literal

from pydantic import BaseModel, Field, model_validator

from ..contracts import Quantity, StepSpan, Word

SCHEMA_VERSION = 2

Tense = Literal["upcoming", "now", "earlier", "afterthought"]
Polarity = Literal["added", "not_added", "optional"]
MentionKind = Literal["ingredient", "doneness", "duration", "tip", "heat", "prep", "tool", "serves"]
EventKind = Literal["add", "stir", "heat", "transfer", "state_change"]
Group = Literal["matched", "silent", "unseen"]
Mode = Literal["full", "visual_only", "speech_only"]
QuestionKind = Literal["amount", "which_amount", "same_or_more", "was_it_added", "which_one", "what_was_this"]
Op = Literal["set_amount", "confirm", "reject", "rename", "retime", "choose_event", "merge", "separate", "add"]


class Rejected(Exception):
    """The video cannot become a recipe. The message is written for the user."""


# --- what models return -----------------------------------------------------------

class RawMention(BaseModel):
    kind: MentionKind
    first_word: int
    last_word: int
    ingredient: str | None = Field(None, description="plain English name, for example ghee, milk, carrot")
    tense: Tense = "now"
    polarity: Polarity = "added"
    amount_first: int | None = Field(None, description="first word of the amount or time, number and unit only")
    amount_last: int | None = None
    claimed_low: float | None = None
    claimed_high: float | None = None
    claimed_unit: str | None = None
    takes_back: str | None = Field(None, description="the food she named by mistake and now corrects, in plain English")
    gloss: str | None = Field(None, description="tip, heat, prep, tool and serves only: her meaning in plain English")


class RawSpeech(BaseModel):
    steps: list[StepSpan]
    mentions: list[RawMention]


class RawHit(BaseModel):
    first_tile: int = Field(ge=1, le=9)
    last_tile: int = Field(ge=1, le=9)
    kind: EventKind
    ingredient: str | None = Field(None, description="plain English name, or null if unclear")
    look: str = Field("", description="what it looks like, for example white powder")
    confidence: float = Field(ge=0, le=1)


class RawSheet(BaseModel):
    hits: list[RawHit]


class Finding(BaseModel):
    verdict: Literal["found", "not_found", "cannot_tell"]
    ingredient: str | None = None
    start: float | None = None
    end: float | None = None
    confidence: float = Field(ge=0, le=1)


class RawAmount(BaseModel):
    visible: bool = Field(description="true only if the amount itself can be seen")
    low: float | None = None
    high: float | None = None
    unit: str | None = None
    scale_reference: str | None = Field(None, description="object used to judge size, or null")
    confidence: float = Field(ge=0, le=1)


class Typical(BaseModel):
    """A usual amount for this dish. Never evidence, never copied into a quantity."""

    item_id: str
    low: float
    high: float
    unit: str


class RawStep(BaseModel):
    id: str
    text: str
    look_for: str | None = None


class RawRecipe(BaseModel):
    steps: list[RawStep]
    typical: list[Typical] = []


class RawLaid(BaseModel):
    ingredient: str
    preparation: str | None = None
    picture: int = Field(description="number of the frame that shows it best")
    confidence: float = Field(ge=0, le=1)


class RawSpread(BaseModel):
    laid_out: list[RawLaid] = []
    tools: list[str] = []


class Trouble(BaseModel):
    step: str | None = None
    problem: str = Field(max_length=200)
    rescue: str = Field(max_length=300)


class Swap(BaseModel):
    ingredient: str = Field(max_length=80)
    instead: str = Field(max_length=120)
    changes: str = Field("", max_length=200)


class RawLine(BaseModel):
    id: str
    text: str = Field(max_length=300)


class RawLines(BaseModel):
    lines: list[RawLine]


class RawHelp(BaseModel):
    covers: Literal["whole", "stops_early", "starts_late", "unclear"]
    missing: str | None = Field(None, max_length=300)
    minutes_low: int | None = None
    minutes_high: int | None = None
    serves_low: int | None = None
    serves_high: int | None = None
    problems: list[Trouble] = []
    swaps: list[Swap] = []
    keep: str | None = Field(None, max_length=300)


# --- what the engine stores -------------------------------------------------------

class Mention(BaseModel):
    id: str
    kind: MentionKind
    first_word: int
    last_word: int
    start: float
    end: float
    quote: str
    ingredient: str | None = None
    tense: Tense = "now"
    polarity: Polarity = "added"
    amount_quote: str | None = None
    heard: Quantity | None = None  # parsed by code from amount_quote
    unclear: bool = False  # the recording garbles the number itself
    takes_back: str | None = None  # an earlier name, or this same one if only the amount was wrong
    claimed: Quantity | None = None  # the model's reading when code cannot check it; only pre-fills a question
    gloss: str | None = None  # her tip, heat, preparation, tool or number of people, in English


class Event(BaseModel):
    id: str
    kind: EventKind
    start: float
    end: float
    ingredient: str | None = None
    look: str = ""
    confidence: float = Field(ge=0, le=1)
    frames: list[float] = []
    detectors: list[str] = []

    @model_validator(mode="after")
    def ordered(self):
        if self.start > self.end:
            raise ValueError("event ends before it starts")
        return self


class Item(BaseModel):
    """One ingredient addition, after speech and video are reconciled."""

    id: str
    group: Group
    name: str | None
    start: float
    end: float
    mention_ids: list[str] = []
    event_ids: list[str] = []
    polarity: Polarity = "added"
    confidence: float = 1.0
    quantity: Quantity = Quantity(source="unknown")
    evidence_frames: list[float] = []  # frames an estimated amount rests on
    scale_reference: str | None = None
    ambiguous_with: list[str] = []  # other events the words could mean
    conflict: str | None = None
    heard_options: list[Quantity] = []  # she gave different amounts for this one pour
    separate: bool = False  # a person said this is extra, not part of an earlier amount
    placed: bool = False  # a person chose the time, so the events no longer say when
    doubt: Literal["unclear", "unusual"] | None = None  # why a known amount is worth checking with her
    typical: Typical | None = None
    suggestion: Quantity | None = None
    certain: bool = False  # a person settled that this was added
    rejected: bool = False

    @property
    def included(self) -> bool:
        if self.rejected or self.polarity == "not_added" or not self.name:
            return False
        return self.certain or self.group != "silent" or self.confidence >= 0.6


class WrittenStep(BaseModel):
    """Text holds {item:i3} and {time:m4}. Code fills in names and numbers when it is read."""

    id: str
    text: str
    look_for: str | None = None
    start: float
    end: float
    reference_frame: float | None = None


class AskDadi(BaseModel):
    id: str
    kind: QuestionKind
    item_id: str
    prompt: str
    start: float
    end: float
    options: list[str] = []
    amounts: list[Quantity] = []
    other_id: str | None = None
    suggestion: Quantity | None = None


class Asked(BaseModel):
    """A question as she would read it. Only used while the English still says the same."""

    english: str
    hers: str


class Laid(BaseModel):
    """An ingredient seen ready on the counter. Being there does not mean it was used."""

    name: str
    preparation: str | None = None
    frame: float
    confidence: float = 1.0


class Help(RawHelp):
    """General knowledge about the dish, not hers. Always shown apart."""


class Gap(BaseModel):
    start: float
    end: float
    reason: str


class Coverage(BaseModel):
    partial: bool = False
    gaps: list[Gap] = []
    notes: list[str] = []
    cost_usd: dict[str, float] = {}
    seconds: dict[str, float] = {}


class Correction(BaseModel):
    op: Op
    item_id: str | None = None
    name: str | None = Field(None, min_length=1, max_length=80)
    low: float | None = Field(None, ge=0, allow_inf_nan=False)
    high: float | None = Field(None, ge=0, allow_inf_nan=False)
    unit: str | None = Field(None, min_length=1, max_length=40)
    start: float | None = Field(None, ge=0, allow_inf_nan=False)
    end: float | None = Field(None, ge=0, allow_inf_nan=False)
    other_id: str | None = None


class Timeline(BaseModel):
    schema_version: int = SCHEMA_VERSION
    title: str
    duration: float
    mode: Mode
    words: list[Word] = []
    silences: list[tuple[float, float]] = []
    mentions: list[Mention] = []
    events: list[Event] = []
    items: list[Item] = []
    steps: list[WrittenStep] = []
    questions: list[AskDadi] = []
    laid: list[Laid] = []
    tools: list[str] = []
    help: Help | None = None
    her_language: str | None = None  # when it is not English
    asked: dict[str, Asked] = {}
    coverage: Coverage = Coverage()
    base_items: list[Item] = []  # before any correction, so edits can be replayed
    log: list[Correction] = []
    revision: int = 0  # how many entries of the log are applied


# --- what queries return ----------------------------------------------------------

class Moment(BaseModel):
    t: float
    step_id: str | None = None
    words: str = ""
    event_ids: list[str] = []
    item_ids: list[str] = []  # everything added by now
    score: float | None = None


class Cut(BaseModel):
    start: float
    end: float
    caption: str = ""
    item_ids: list[str] = []


class EditList(BaseModel):
    preset: str
    cuts: list[Cut]
    crossfade_ms: int = 80
    seconds: float
    left_out: int = 0  # additions that did not fit


class Evidence(BaseModel):
    item_id: str
    group: Group
    quotes: list[str]
    frames: list[float]
    clip: Cut
    why: str
