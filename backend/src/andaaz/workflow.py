"""Step Functions task handlers. Each takes the workflow state and returns a small dict."""
import json
import logging
import os
from contextlib import closing

from botocore.exceptions import ClientError

from . import pipeline
from .api.store import RecipeStore
from .contracts import Recipe
from .transcript import frame_name, job_params, parse_words

log = logging.getLogger(__name__)


def _prefix(event: dict) -> str:
    return f"work/{event['sub']}/{event['recipeId']}"


def transcribe_start(event: dict, client, bucket: str) -> dict:
    name = f"andaaz-{event['execution']}"
    params = job_params(name, bucket, event["sub"], event["recipeId"], event["languages"])
    try:
        client.start_transcription_job(**params)
    except ClientError as exc:
        if exc.response["Error"]["Code"] != "ConflictException":  # a retry of a job that already started
            raise
    return {"jobName": name}


def transcribe_check(event: dict, client) -> dict:
    name = event["transcribe"]["jobName"]
    job = client.get_transcription_job(TranscriptionJobName=name)["TranscriptionJob"]
    status = job["TranscriptionJobStatus"]
    if status == "FAILED":
        raise RuntimeError(f"Transcribe failed: {job.get('FailureReason', 'unknown')}")
    return {"jobName": name, "status": status}


def understand(event: dict, s3, bucket: str, measures: dict[str, float] | None = None) -> dict:
    prefix = _prefix(event)

    def load(key: str) -> bytes:
        with closing(s3.get_object(Bucket=bucket, Key=f"{prefix}/{key}")["Body"]) as stream:
            return stream.read()

    words = parse_words(json.loads(load("transcript.json")))
    if not words:
        raise pipeline.NoSpeech("no speech was recognised in the video")
    duration = float(event["prepared"]["duration"])
    frames = pipeline.frame_reader(lambda name: load(f"frames/{name}"), duration)
    recipe = pipeline.run_agents(words, duration, frames, measures or {}, event["title"])
    return recipe.model_dump(mode="json")


def _key(event: dict) -> dict:
    return {"PK": f"USER#{event['sub']}", "SK": f"RECIPE#{event['recipeId']}"}


def _update(table, event: dict, expression: str, names: dict, values: dict) -> None:
    """Only touches a recipe that is still being processed, so a deleted one stays deleted."""
    prefix = f"{event['recipeId']}-"
    if not event["execution"].startswith(prefix):
        raise ValueError("Unexpected workflow execution name")
    try:
        table.update_item(
            Key=_key(event),
            ConditionExpression="#s = :processing AND attempt = :attempt AND attribute_not_exists(deleting)",
            UpdateExpression=expression,
            ExpressionAttributeNames={"#s": "status", **names},
            ExpressionAttributeValues={":processing": "PROCESSING", ":attempt": event["execution"][len(prefix):], **values},
        )
    except table.meta.client.exceptions.ConditionalCheckFailedException:
        log.info("recipe %s is gone or no longer processing; result discarded", event["recipeId"])


def publish(event: dict, table) -> dict:
    recipe = Recipe.model_validate(event["recipe"])
    _update(table, event, "SET #s = :ready, recipe = :recipe REMOVE startPending, stage, failure", {},
            {":ready": "READY", ":recipe": recipe.model_dump_json()})
    return {"status": "READY"}


def mark_failed(event: dict, table) -> dict:
    cause = str((event.get("error") or {}).get("Error") or "unknown")
    _update(table, event, "SET #s = :failed, failure = :why REMOVE startPending, stage", {},
            {":failed": "FAILED", ":why": cause[:200]})
    return {"status": "FAILED"}


def _stage(event: dict, table, stage: str) -> None:
    log.info(json.dumps({"recipeId": event["recipeId"], "stage": stage}))
    _update(table, event, "SET stage = :stage", {}, {":stage": stage})


# Lambda entry points ---------------------------------------------------------------

def _aws(service: str):
    import boto3

    return boto3.client(service)


def _table():
    import boto3

    return boto3.resource("dynamodb").Table(os.environ["TABLE"])


def handle_transcribe_start(event, context):
    _stage(event, _table(), "TRANSCRIBE")
    return transcribe_start(event, _aws("transcribe"), os.environ["MEDIA_BUCKET"])


def handle_transcribe_check(event, context):
    return transcribe_check(event, _aws("transcribe"))


def handle_understand(event, context):
    table = _table()
    _stage(event, table, "UNDERSTAND")
    return understand(event, _aws("s3"), os.environ["MEDIA_BUCKET"], RecipeStore(table).measures(event["sub"]))


def handle_publish(event, context):
    return publish(event, _table())


def handle_mark_failed(event, context):
    return mark_failed(event, _table())
