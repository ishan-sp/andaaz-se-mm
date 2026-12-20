"""API Gateway HTTP API v2 handler for the Andaaz Se recipe workflow."""

import base64
import binascii
import json
import logging
import os
import re
from datetime import datetime
from typing import Literal
from uuid import uuid4
from zoneinfo import ZoneInfo

import boto3
from botocore.exceptions import BotoCoreError, ClientError
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from ..contracts import Quantity, Recipe
from ..agents import coach as pan
from ..engine import assistant, corrections, story
from ..engine.contracts import SCHEMA_VERSION, Correction, Timeline
from ..engine.index import FrameIndex
from ..engine.llm import Models
from ..engine.view import TimelineView
from ..transcript import LANGUAGES, frame_name
from .store import Conflict, DailyLimit, RecipeStore

log = logging.getLogger(__name__)
ID = re.compile(r"[A-Za-z0-9-]{1,64}")
MEASURE_NAME = re.compile(r"[a-z][a-z0-9 -]{0,39}")
IST = ZoneInfo("Asia/Kolkata")
START_REJECTIONS = {
    "AccessDeniedException", "InvalidArn", "InvalidExecutionInput", "InvalidName",
    "StateMachineDoesNotExist", "StateMachineDeleting", "ValidationException",
}


class CreateRecipe(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", str_strip_whitespace=True)

    title: str = Field(min_length=1, max_length=150)
    languages: list[str] = Field(min_length=1, max_length=5)
    consent: bool


class Answer(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", str_strip_whitespace=True)

    questionId: str = Field(min_length=1, max_length=150)
    low: float = Field(ge=0, allow_inf_nan=False)
    high: float = Field(ge=0, allow_inf_nan=False)
    unit: str = Field(min_length=1, max_length=40)
    version: int = Field(ge=0)


class Reply(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    questionId: str = Field(min_length=1, max_length=150)
    choice: str | None = Field(None, min_length=1, max_length=80)
    low: float | None = Field(None, ge=0, le=100_000, allow_inf_nan=False)
    high: float | None = Field(None, ge=0, le=100_000, allow_inf_nan=False)
    unit: str | None = Field(None, min_length=1, max_length=40)


class Edit(BaseModel):
    """One change. `key` is made by the client, so sending the same change twice is safe."""

    model_config = ConfigDict(extra="forbid")

    version: int = Field(ge=0)
    key: str = Field(pattern=r"^[A-Za-z0-9-]{8,64}$")
    action: Literal["answer", "correct", "undo", "redo", "restore"]
    answer: Reply | None = None
    correction: Correction | None = None
    revision: int | None = Field(None, ge=0)


class Ask(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    text: str = Field(min_length=1, max_length=300)
    at: float = Field(0, ge=0, allow_inf_nan=False)
    before: str = Field("", max_length=700)  # the last question and its answer


class Measure(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    millilitres: float = Field(gt=0, le=5000, allow_inf_nan=False)


class CoachPhoto(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    stepId: str = Field(min_length=1, max_length=150)
    imageBase64: str = Field(max_length=2_796_204)


class RequestError(Exception):
    def __init__(self, status: int, message: str, **extra):
        super().__init__(message)
        self.status, self.extra = status, extra


def response(status: int, value: dict | None = None) -> dict:
    return {
        "statusCode": status,
        "headers": {"content-type": "application/json", "cache-control": "no-store"},
        "body": json.dumps(value, ensure_ascii=False) if value is not None else "",
    }


def body(event: dict, model: type[BaseModel]):
    try:
        data = event.get("body") or ""
        if event.get("isBase64Encoded"):
            data = base64.b64decode(data, validate=True)
        return model.model_validate_json(data)
    except (ValidationError, binascii.Error) as exc:
        raise RequestError(400, "Invalid request body.") from exc


def summary(item: dict) -> dict:
    return {
        "recipeId": item["SK"].removeprefix("RECIPE#"),
        "title": item["title"],
        "languages": item["languages"],
        "status": item["status"],
        "version": int(item["version"]),
    }


def create_recipe(event: dict, sub: str, store: RecipeStore, s3, bucket: str) -> dict:
    draft = body(event, CreateRecipe)
    if not draft.consent:
        raise RequestError(400, "Consent is required before uploading.")
    if set(draft.languages) - LANGUAGES or len(set(draft.languages)) != len(draft.languages):
        raise RequestError(400, "Choose up to five different supported languages.")
    recipe_id = str(uuid4())
    upload = s3.generate_presigned_post(
        bucket, f"raw/{sub}/{recipe_id}/source",
        Fields={"Content-Type": "video/mp4"},
        Conditions=[["content-length-range", 1, 1_073_741_824], ["starts-with", "$Content-Type", "video/"]],
        ExpiresIn=600,
    )
    store.create(sub, recipe_id, draft.title, draft.languages)
    return response(201, {"recipeId": recipe_id, "upload": upload})


def process(item: dict, sub: str, recipe_id: str, store: RecipeStore, s3, bucket: str, sfn, arn: str) -> dict:
    if item["status"] == "PROCESSING" and item.get("startPending"):
        attempt = item["attempt"]
    else:
        # A finished recipe is only read again if an older engine made it. Anything else would pay twice.
        again = item["status"] == "READY" and older(timeline_of(item, sub, recipe_id, s3, bucket))
        if item["status"] not in ("CREATED", "FAILED") and not again:
            raise Conflict
        if not exists(s3, bucket, f"raw/{sub}/{recipe_id}/source"):
            raise RequestError(409, "Upload the video before processing.")
        if not arn:
            raise RequestError(503, "Recipe processing is not available yet.")
        attempt = uuid4().hex
        store.reserve_run(sub, recipe_id, datetime.now(IST).date().isoformat(), attempt, again)

    payload = {"sub": sub, "recipeId": recipe_id, "title": item["title"], "languages": item["languages"]}
    try:
        sfn.start_execution(stateMachineArn=arn, name=f"{recipe_id}-{attempt}", input=json.dumps(payload))
    except ClientError as exc:
        code = exc.response["Error"]["Code"]
        if code != "ExecutionAlreadyExists":
            if code in START_REJECTIONS:
                store.finish_start(sub, recipe_id, attempt, failed=True)
            raise RequestError(503, "Could not start processing. Try again.") from exc
    except BotoCoreError as exc:
        # A timed-out request may already have started; retry with the same name and input.
        raise RequestError(503, "Could not confirm processing. Try again.") from exc
    store.finish_start(sub, recipe_id, attempt)
    return response(202, {"status": "PROCESSING"})


def details(item: dict, sub: str, recipe_id: str, s3, bucket: str) -> dict:
    data = summary(item)
    if item["status"] != "READY":
        if item["status"] == "PROCESSING" and item.get("stage"):
            data["stage"] = item["stage"]
        if item.get("startedAt"):
            data["startedAt"] = item["startedAt"]
        if item["status"] == "FAILED" and " " in item.get("failure", ""):  # our own words, not an error name
            data["reason"] = item["failure"]
        return data
    recipe = Recipe.model_validate_json(item["recipe"])
    prefix = f"work/{sub}/{recipe_id}"

    def sign(path: str) -> str:
        return s3.generate_presigned_url(
            "get_object", Params={"Bucket": bucket, "Key": f"{prefix}/{path}"}, ExpiresIn=900,
        )

    data["recipe"] = recipe.model_dump(mode="json")
    data["proxyUrl"] = sign("proxy.mp4")
    data["frameUrls"] = {
        step.id: sign(f"frames/{frame_name(step.reference_frame)}")
        for step in recipe.steps if step.reference_frame is not None
    }
    return data


# --- the story: one document for every screen -------------------------------------------

EXPIRED = "The recording is no longer kept, so this recipe can be read but not changed."
OLDER = "An earlier version of Andaaz Se read this video. Read it again to see amounts, moments and corrections."
IMPROVED = "Andaaz Se reads videos better now. You can have this one read again. Answers and changes you gave start over."
MAX_EDITS = 300
LINK_S = 900


def older(tl: Timeline | None) -> bool:
    """Made by an earlier version of the engine."""
    return tl is None or tl.schema_version < SCHEMA_VERSION


def timeline_of(item: dict, sub: str, recipe_id: str, s3, bucket: str) -> Timeline | None:
    """The engine's timeline, with this recipe's saved edits on top. None if the recording has expired."""
    try:
        with s3.get_object(Bucket=bucket, Key=f"work/{sub}/{recipe_id}/timeline.json")["Body"] as data:
            base = Timeline.model_validate_json(data.read())
        log_ = [Correction.model_validate(c) for c in json.loads(item.get("edits", "[]"))]
        return corrections.replay(base, log_, int(item.get("revision", 0)))
    except ClientError as exc:
        if exc.response["Error"]["Code"] in ("NoSuchKey", "404"):
            return None
        raise
    except (ValidationError, corrections.CorrectionError) as exc:  # made by an older engine
        log.error("Timeline unreadable: %s", type(exc).__name__)
        return None


def how_it_was_made(item: dict, sub: str, recipe_id: str, s3, bucket: str) -> dict:
    """What the engine did to this video. Recipes made before this was kept show what can be worked out again."""
    from ..engine import making  # it draws pictures, which no other request needs

    prefix = f"work/{sub}/{recipe_id}"
    read = opener(s3, bucket, prefix)
    if (made := json.loads(read("making.json") or b"{}")).get("version") == making.VERSION:
        made["image"] = s3.generate_presigned_url(
            "get_object", Params={"Bucket": bucket, "Key": f"{prefix}/making.jpg"}, ExpiresIn=LINK_S)
        return made
    tl = timeline_of({**item, "edits": "[]", "revision": 0}, sub, recipe_id, s3, bucket)
    if tl is None:
        raise RequestError(404, "The recording is no longer kept, so there is nothing left to show.")
    made = making.build(tl, json.loads(read("signals.json") or b"{}"))
    picture, made["frames"] = making.storyboard(framer(read), making.frame_times(made, last_frame(tl.duration), 96))
    made["image"] = "data:image/jpeg;base64," + base64.b64encode(picture).decode()
    return made


def exists(s3, bucket: str, key: str) -> bool:
    try:
        s3.head_object(Bucket=bucket, Key=key)
        return True
    except ClientError as exc:
        if exc.response.get("ResponseMetadata", {}).get("HTTPStatusCode") == 404:
            return False
        raise


def tell(item: dict, tl: Timeline | None, sub: str, recipe_id: str, store: RecipeStore, s3, bucket: str) -> dict:
    def sign(path: str) -> str:
        return s3.generate_presigned_url(
            "get_object", Params={"Bucket": bucket, "Key": f"work/{sub}/{recipe_id}/{path}"}, ExpiresIn=LINK_S)

    if tl is None:
        made = story.from_recipe(Recipe.model_validate_json(item["recipe"]), EXPIRED)
        if exists(s3, bucket, f"work/{sub}/{recipe_id}/proxy.mp4"):
            made.media = story.Media(video=sign("proxy.mp4"), expires_in=LINK_S)
            made.read_only, made.reread = OLDER, exists(s3, bucket, f"raw/{sub}/{recipe_id}/source")
    else:
        made = story.build(tl, store.measures(sub))
        last = last_frame(tl.duration)
        times = {t for a in made.additions for t in a.frames} | {w.frame for w in made.waiting} | {s.frame for s in made.steps if s.frame is not None}
        made.media = story.Media(video=sign("proxy.mp4"), expires_in=LINK_S, frames={
            f"{t:g}": sign(f"frames/{frame_name(min(round(t * 2) / 2, last))}") for t in sorted(times)})
        if older(tl) and exists(s3, bucket, f"raw/{sub}/{recipe_id}/source"):
            made.reread, made.notes = True, [IMPROVED]
    made.version = int(item["version"])
    return made.model_dump(mode="json")


def change(request: Edit, tl: Timeline) -> Timeline:
    try:
        if request.action == "undo":
            return corrections.undo(tl)
        if request.action == "redo":
            return corrections.redo(tl)
        if request.action == "restore" and request.revision is not None:
            return corrections.as_of(tl, request.revision)
        if request.action == "answer" and request.answer:
            a = request.answer
            edit = corrections.answer(tl, a.questionId, a.choice, a.low, a.high, a.unit)
        elif request.action == "correct" and request.correction:
            edit = request.correction
        else:
            raise RequestError(400, "Invalid request body.")
        if tl.revision >= MAX_EDITS:
            raise RequestError(400, "This recipe has reached its limit of changes.")
        if edit.op == "set_amount" and edit.unit:
            edit.unit = story.clean_unit(edit.unit)
            if edit.unit in story.SECONDS:
                raise RequestError(400, "Choose a kitchen unit, such as tbsp, cup or g.")
        return corrections.apply(tl, edit)
    except corrections.CorrectionError as exc:
        raise RequestError(400, str(exc)) from exc


def save(item: dict, new: Timeline, key: str, sub: str, recipe_id: str, store: RecipeStore) -> dict:
    """The log, the version and the readable recipe change together, or not at all."""
    edits = json.dumps([c.model_dump(exclude_none=True) for c in new.log], ensure_ascii=False)
    keys = [*json.loads(item.get("editKeys", "[]")), key][-20:]
    recipe = TimelineView(new).recipe().model_dump_json()
    store.save_edits(sub, recipe_id, int(item["version"]), recipe, edits, new.revision, json.dumps(keys))
    learn(new, sub, store)
    return {**item, "version": int(item["version"]) + 1, "recipe": recipe, "edits": edits, "revision": new.revision}


def learn(tl: Timeline, sub: str, store: RecipeStore) -> None:
    """Remembers what her vague words meant. Never allowed to spoil an edit that is already saved."""
    last = tl.log[tl.revision - 1] if tl.revision == len(tl.log) and tl.log else None
    item = next((i for i in tl.items if last and last.op == "set_amount" and i.id == last.item_id), None)
    if item is None or not item.name:
        return
    # What she named by mistake and took back says nothing about the right food.
    slips = {m.takes_back for m in tl.mentions if m.id in item.mention_ids} - {item.name}
    for m in tl.mentions:
        if m.id in item.mention_ids and m.heard is None and m.ingredient and m.ingredient not in slips:
            try:
                corrections.learn(store.table, sub, m.quote, item.name, item.quantity)
            except (ClientError, BotoCoreError, corrections.CorrectionError) as exc:
                log.warning("Habit not saved: %s", type(exc).__name__)


def edit(event: dict, item: dict, sub: str, recipe_id: str, store: RecipeStore, s3, bucket: str) -> dict:
    request = body(event, Edit)
    if item["status"] != "READY":
        raise Conflict
    tl = timeline_of(item, sub, recipe_id, s3, bucket)
    if request.key in json.loads(item.get("editKeys", "[]")):  # the first try worked, its reply was lost
        return response(200, tell(item, tl, sub, recipe_id, store, s3, bucket))
    if tl is None:
        raise RequestError(410, EXPIRED)
    stale = "This recipe changed on another device. Here is the latest version."
    if int(item["version"]) != request.version:
        raise RequestError(409, stale, story=tell(item, tl, sub, recipe_id, store, s3, bucket))
    new = change(request, tl)
    try:
        saved = save(item, new, request.key, sub, recipe_id, store)
    except Conflict:
        fresh = store.get(sub, recipe_id)
        if not fresh or fresh["status"] != "READY" or fresh.get("deleting"):
            raise
        latest = timeline_of(fresh, sub, recipe_id, s3, bucket)
        raise RequestError(409, stale, story=tell(fresh, latest, sub, recipe_id, store, s3, bucket)) from None
    return response(200, tell(saved, new, sub, recipe_id, store, s3, bucket))


MAX_ASKS = 100  # per recipe, so nobody can run up a bill


def question_models() -> Models:
    return Models(assistant.CAP, lambda: 100)  # API Gateway stops waiting after 25 seconds anyway


def opener(s3, bucket: str, prefix: str):
    """Reads this recipe's files. None if one is missing."""
    def read(path: str) -> bytes | None:
        try:
            with s3.get_object(Bucket=bucket, Key=f"{prefix}/{path}")["Body"] as data:
                return data.read()
        except ClientError as exc:
            if exc.response["Error"]["Code"] in ("NoSuchKey", "404"):
                return None
            raise
    return read


def framer(read):
    def frame(t: float) -> bytes:
        data = read(f"frames/{frame_name(t)}")
        if data is None:
            raise FileNotFoundError(frame_name(t))
        return data
    return frame


def last_frame(duration: float) -> float:
    return max(0.0, (int(duration * 2) - 1) / 2)


def ask(event: dict, item: dict, sub: str, recipe_id: str, store: RecipeStore, s3, bucket: str) -> dict:
    request = body(event, Ask)
    if item["status"] != "READY":
        raise Conflict
    tl = timeline_of(item, sub, recipe_id, s3, bucket)
    if tl is None:
        raise RequestError(410, "The recording is no longer kept, so questions about it can't be answered.")

    def models() -> Models:
        ready = question_models()
        if not store.count_ask(sub, recipe_id, MAX_ASKS):
            raise RequestError(429, "This recipe has reached its limit of questions.")
        return ready

    read = opener(s3, bucket, f"work/{sub}/{recipe_id}")

    def index() -> FrameIndex | None:  # recipes made before this was kept are looked at where they are paused
        data = read("index.npz")
        return FrameIndex.load(data) if data else None

    try:
        reply = assistant.ask(tl, request.text, request.at, models, assistant.Eyes(framer(read), last_frame(tl.duration), index),
                              request.before)
    except RequestError:
        raise
    except Exception as exc:
        log.warning("question not answered: %s", type(exc).__name__)
        raise RequestError(503, "I couldn't answer that just now. Try again in a moment.") from exc
    return response(200, reply.model_dump(mode="json", exclude_none=True))


def answer(event: dict, item: dict, sub: str, recipe_id: str, store: RecipeStore, s3, bucket: str) -> dict:
    reply = body(event, Answer)
    if item["status"] != "READY" or item["version"] != reply.version:
        raise Conflict
    if reply.low > reply.high:
        raise RequestError(400, "The low amount cannot exceed the high amount.")
    tl = timeline_of(item, sub, recipe_id, s3, bucket)
    if tl is not None:
        if reply.questionId not in {q.id for q in tl.questions}:
            raise RequestError(404, "Question not found.")
        request = Edit(version=reply.version, key=uuid4().hex, action="answer", answer=Reply(
            questionId=reply.questionId, low=reply.low, high=reply.high, unit=reply.unit))
        saved = save(item, change(request, tl), request.key, sub, recipe_id, store)
        return response(200, {"recipe": json.loads(saved["recipe"]), "version": saved["version"]})
    recipe = Recipe.model_validate_json(item["recipe"])
    question = next((q for q in recipe.questions if q.id == reply.questionId), None)
    if question is None:
        raise RequestError(404, "Question not found.")
    quantity = Quantity(source="confirmed", low=reply.low, high=reply.high, unit=reply.unit)
    for ingredient in recipe.ingredients:
        if ingredient.cue_id == question.cue_id and ingredient.quantity.source == "unknown":
            ingredient.quantity = quantity
    recipe.questions = [q for q in recipe.questions if q.id != reply.questionId]
    store.save_answer(sub, recipe_id, reply.version, recipe.model_dump_json())
    return response(200, {"recipe": recipe.model_dump(mode="json"), "version": reply.version + 1})


def coach(event: dict, item: dict, sub: str, recipe_id: str, store: RecipeStore, s3, bucket: str) -> dict:
    if item["status"] != "READY":
        raise Conflict
    photo = body(event, CoachPhoto)
    try:
        image = pan.jpeg_bytes(photo.imageBase64)
    except ValueError as exc:
        raise RequestError(400, str(exc)) from exc
    recipe = Recipe.model_validate_json(item["recipe"])
    step = next((step for step in recipe.steps if step.id == photo.stepId), None)
    if step is None:
        raise RequestError(404, "Step not found.")
    if step.reference_frame is None:
        return response(200, {"verdict": "cannot_tell", "advice": "There is no picture of her pan at this step."})
    prefix = f"work/{sub}/{recipe_id}"
    read = opener(s3, bucket, prefix)
    times = pan.her_frames(step.start, step.reference_frame)
    if read(f"frames/{frame_name(times[-1])}") is None:
        return response(200, {"verdict": "cannot_tell", "advice": "Her video is no longer kept, so there is nothing to compare with."})
    tl = timeline_of(item, sub, recipe_id, s3, bucket)
    heat = next((s.heat for s in story.build(tl).steps if s.id == step.id), None) if tl else None
    store.reserve_coaching(sub, datetime.now(IST).date().isoformat())
    try:
        result = pan.compare_photo(image, times, framer(read), step.look_for, heat, Models(pan.CAP, lambda: 100))
    except Exception as exc:
        log.warning("photo not compared: %s", type(exc).__name__)
        raise RequestError(503, "The photo couldn't be compared just now. Try again in a moment.") from exc
    data = result.model_dump(mode="json")
    if result.match is not None:
        data["matchUrl"] = s3.generate_presigned_url(
            "get_object", Params={"Bucket": bucket, "Key": f"{prefix}/frames/{frame_name(result.match)}"}, ExpiresIn=LINK_S)
    return response(200, data)


def delete_recipe(sub: str, recipe_id: str, store: RecipeStore, s3, bucket: str) -> dict:
    store.begin_delete(sub, recipe_id)
    for folder in ("raw", "work"):
        for page in s3.get_paginator("list_objects_v2").paginate(Bucket=bucket, Prefix=f"{folder}/{sub}/{recipe_id}/"):
            objects = [{"Key": obj["Key"]} for obj in page.get("Contents", [])]
            if objects and s3.delete_objects(Bucket=bucket, Delete={"Objects": objects}).get("Errors"):
                raise RequestError(503, "Could not remove all media. Try again.")
    store.delete(sub, recipe_id)
    return response(204)


def dispatch(event: dict, store: RecipeStore, s3, bucket: str, sfn, arn: str) -> dict:
    jwt = event.get("requestContext", {}).get("authorizer", {}).get("jwt", {})
    sub = jwt.get("claims", {}).get("sub")
    if not isinstance(sub, str) or not ID.fullmatch(sub):
        return response(401, {"message": "Sign in to continue."})

    route = event.get("routeKey")
    try:
        if route == "POST /recipes":
            return create_recipe(event, sub, store, s3, bucket)
        if route == "GET /recipes":
            return response(200, {"recipes": [summary(i) for i in store.list(sub) if not i.get("deleting")]})
        if route == "GET /measures":
            return response(200, {"measures": store.measures(sub)})
        if route == "PUT /measures/{name}":
            name = ((event.get("pathParameters") or {}).get("name") or "").strip().lower()
            if not MEASURE_NAME.fullmatch(name):
                raise RequestError(400, "Use a short measure name with letters, digits, spaces or hyphens.")
            measure = body(event, Measure)
            store.save_measure(sub, name, measure.millilitres)
            return response(200, {"name": name, "millilitres": measure.millilitres})

        recipe_id = (event.get("pathParameters") or {}).get("id")
        if not isinstance(recipe_id, str) or not ID.fullmatch(recipe_id):
            raise RequestError(404, "Recipe not found.")
        item = store.get(sub, recipe_id)
        if not item or (item.get("deleting") and route != "DELETE /recipes/{id}"):
            raise RequestError(404, "Recipe not found.")
        if route == "GET /recipes/{id}":
            return response(200, details(item, sub, recipe_id, s3, bucket))
        if route == "POST /recipes/{id}/process":
            return process(item, sub, recipe_id, store, s3, bucket, sfn, arn)
        if route == "POST /recipes/{id}/answers":
            return answer(event, item, sub, recipe_id, store, s3, bucket)
        if route == "GET /recipes/{id}/story":
            if item["status"] != "READY":
                raise Conflict
            tl = timeline_of(item, sub, recipe_id, s3, bucket)
            return response(200, tell(item, tl, sub, recipe_id, store, s3, bucket))
        if route == "GET /recipes/{id}/making":
            if item["status"] != "READY":
                raise Conflict
            return response(200, how_it_was_made(item, sub, recipe_id, s3, bucket))
        if route == "POST /recipes/{id}/ask":
            return ask(event, item, sub, recipe_id, store, s3, bucket)
        if route == "POST /recipes/{id}/edits":
            return edit(event, item, sub, recipe_id, store, s3, bucket)
        if route == "POST /recipes/{id}/coach":
            return coach(event, item, sub, recipe_id, store, s3, bucket)
        if route == "DELETE /recipes/{id}":
            return delete_recipe(sub, recipe_id, store, s3, bucket)
        raise RequestError(404, "Route not found.")
    except RequestError as exc:
        return response(exc.status, {"message": str(exc), **exc.extra})
    except Conflict:
        return response(409, {"message": "Recipe is busy or has changed. Refresh and try again."})
    except DailyLimit:
        return response(429, {"message": "Daily limit of five processing runs reached."})
    except (ClientError, BotoCoreError, ValidationError) as exc:
        log.error("Recipe API failed: %s", type(exc).__name__)
        return response(500, {"message": "Could not complete the request."})


def handler(event, context):
    store = RecipeStore(boto3.resource("dynamodb").Table(os.environ["TABLE"]))
    return dispatch(event, store, boto3.client("s3"), os.environ["MEDIA_BUCKET"], boto3.client("stepfunctions"),
                    os.environ.get("STATE_MACHINE_ARN", ""))
