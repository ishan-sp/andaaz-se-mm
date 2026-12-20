"""The engine's types. Models fill the Raw* shapes; code turns them into the rest."""
from typing import Literal

from pydantic import BaseModel, Field, model_validator

from ..contracts import Quantity, Word

SCHEMA_VERSION = 4  # 3: words and pictures are read together. 4: each step is shown by the work itself. Older recipes can be read again.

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

class RawFood(BaseModel):
    """One helping of one food, the first time it is used."""

    ingredient: str | None = None
    preparation: str | None = None
    said_first: int | None = None
    said_last: int | None = None
    amount_first: int | None = None
    amount_last: int | None = None
    low: float | None = None
    high: float | None = None
    unit: str | None = None
    pour: int | None = None
    lands_from: float | None = None
    lands_to: float | None = None
    use: Literal["added", "optional", "advised"] = "added"
    corrects: str | None = None
    sure: float = Field(1.0, ge=0, le=1)


class RawSpan(BaseModel):
    first_word: int
    last_word: int


class RawDoing(BaseModel):
    """One step of the method, as read from the words and the pictures together."""

    title: str
    first_word: int | None = None
    last_word: int | None = None
    start: float
    end: float
    text: str
    look_for: str | None = None
    look_first: int | None = None
    look_last: int | None = None
    heat: str | None = None
    foods: list[RawFood] = []
    moves: list[int] = []
    times: list[RawSpan] = []
    show_from: float | None = None
    show_to: float | None = None
    film_first: int | None = None
    film_last: int | None = None


class RawTip(RawSpan):
    text: str


class RawUnused(BaseModel):
    ingredient: str
    at: float


class RawReading(BaseModel):
    steps: list[RawDoing] = []
    tips: list[RawTip] = []
    tools: list[str] = []
    serves: RawSpan | None = None
    unused: list[RawUnused] = []
    missing: bool = False


class RawPour(BaseModel):
    """Something seen going in, by a watcher who knows nothing about the recipe."""

    first: float = Field(description="seconds written on the first tile where it is falling, or first seen in the vessel")
    last: float = Field(description="seconds on the last tile where more of it is still arriving")
    what: str = Field(description="plain look first, then a food name only if you can tell, such as 'white powder'")
    source: str = Field(description="what it comes out of: spoon, bowl, hand, packet, grater, tap")
    into: str = Field(description="the vessel it lands in, such as 'steel bowl'")
    sure: float


class RawPours(BaseModel):
    landed: list[RawPour] = []


class RawTile(BaseModel):
    t: float
    held: str = Field(description="what is above the vessel: 'small glass bowl', 'steel spoon', 'empty hand', 'nothing'")
    action: Literal["tips_in", "held_over", "stirs", "none"] = Field(
        description="tips_in: something leaves it into the vessel. held_over: it is above the vessel and nothing is seen falling")
    falls: str | None = Field(None, description="what leaves it, by look, or null")


class RawTiles(BaseModel):
    tiles: list[RawTile]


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
    advised: bool = False  # she forgot it on camera, and says to add it
    gloss: str | None = None  # her tip, heat, preparation, tool or number of people, in English


class Pour(BaseModel):
    """Something went in here, whatever it was."""

    id: str
    start: float
    end: float
    look: str = ""
    out_of: str = ""
    into: str = ""
    sure: float = 1.0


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
    pour: str | None = None  # the pour the blind scan saw
    mention_id: str | None = None  # the words that name it, when the reading already knows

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
    advised: bool = False  # she forgot it on camera, and says to add it
    certain: bool = False  # a person settled that this was added
    rejected: bool = False

    @property
    def included(self) -> bool:
        if self.rejected or self.polarity == "not_added" or not self.name:
            return False
        return self.certain or self.group != "silent" or self.confidence >= 0.6


class Doing(BaseModel):
    """One step as it was read, pointing at mentions and events."""

    title: str
    text: str  # with {1}, {2} for its own foods
    start: float
    end: float
    words: tuple[int, int] | None = None
    film: tuple[int, int] | None = None
    show: tuple[float, float] | None = None  # the seconds where the work itself is seen best
    foods: list[tuple[str | None, str | None]] = []  # (mention, event) of each
    moves: list[str] = []  # events where nothing new goes in: tipped into another vessel, washed, served
    prepared: list[tuple[str | None, str | None]] = []  # (food, how it is prepared)
    times: list[str] = []
    look_for: str | None = None
    heat: str | None = None


class WrittenStep(BaseModel):
    """Text holds {item:i3} and {time:m4}. Code fills in names and numbers when it is read."""

    id: str
    text: str
    look_for: str | None = None
    start: float
    end: float
    reference_frame: float | None = None
    title: str | None = None
    heat: str | None = None
    film: tuple[float, float] | None = None  # the part the short film keeps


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
    prepared: dict[str, str] = {}  # how each food is prepared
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
