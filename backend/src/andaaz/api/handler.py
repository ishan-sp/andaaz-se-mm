"""API Gateway HTTP API v2 handler for the Andaaz Se recipe workflow."""

import base64
import binascii
import json
import logging
import os
import re
from datetime import datetime
from uuid import uuid4
from zoneinfo import ZoneInfo

import boto3
from botocore.exceptions import BotoCoreError, ClientError
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from ..contracts import Quantity, Recipe
from ..agents.coach import compare_photo, jpeg_bytes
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


class Measure(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    millilitres: float = Field(gt=0, le=5000, allow_inf_nan=False)


class CoachPhoto(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    stepId: str = Field(min_length=1, max_length=150)
    imageBase64: str = Field(max_length=2_796_204)


class RequestError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status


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
        if item["status"] not in ("CREATED", "FAILED"):
            raise Conflict
        try:
            s3.head_object(Bucket=bucket, Key=f"raw/{sub}/{recipe_id}/source")
        except ClientError as exc:
            if exc.response.get("ResponseMetadata", {}).get("HTTPStatusCode") == 404:
                raise RequestError(409, "Upload the video before processing.") from exc
            raise
        if not arn:
            raise RequestError(503, "Recipe processing is not available yet.")
        attempt = uuid4().hex
        store.reserve_run(sub, recipe_id, datetime.now(IST).date().isoformat(), attempt)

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


def answer(event: dict, item: dict, sub: str, recipe_id: str, store: RecipeStore) -> dict:
    reply = body(event, Answer)
    if item["status"] != "READY" or item["version"] != reply.version:
        raise Conflict
    if reply.low > reply.high:
        raise RequestError(400, "The low amount cannot exceed the high amount.")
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
        image = jpeg_bytes(photo.imageBase64)
    except ValueError as exc:
        raise RequestError(400, str(exc)) from exc
    recipe = Recipe.model_validate_json(item["recipe"])
    step = next((step for step in recipe.steps if step.id == photo.stepId), None)
    if step is None:
        raise RequestError(404, "Step not found.")
    if not step.look_for or step.reference_frame is None:
        return response(200, {"verdict": "cannot_tell", "advice": "This step has no visual reference to compare."})
    key = f"work/{sub}/{recipe_id}/frames/{frame_name(step.reference_frame)}"
    try:
        with s3.get_object(Bucket=bucket, Key=key)["Body"] as reference:
            frame = reference.read()
    except s3.exceptions.NoSuchKey:
        return response(200, {"verdict": "cannot_tell", "advice": "The reference image is no longer available."})
    store.reserve_coaching(sub, datetime.now(IST).date().isoformat())
    return response(200, compare_photo(image, frame, step.look_for).model_dump(mode="json"))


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
            return answer(event, item, sub, recipe_id, store)
        if route == "POST /recipes/{id}/coach":
            return coach(event, item, sub, recipe_id, store, s3, bucket)
        if route == "DELETE /recipes/{id}":
            return delete_recipe(sub, recipe_id, store, s3, bucket)
        raise RequestError(404, "Route not found.")
    except RequestError as exc:
        return response(exc.status, {"message": str(exc)})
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
