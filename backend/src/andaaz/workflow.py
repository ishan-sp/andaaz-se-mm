"""Step Functions task handlers. Each takes the workflow state and returns a small dict."""
import json
import logging
import os

from botocore.exceptions import ClientError

from .api.store import RecipeStore
from .engine import corrections, stages
from .engine.llm import clock
from .engine.view import TimelineView
from .transcript import job_params

log = logging.getLogger(__name__)


def transcribe_start(event: dict, client, files: stages.Files) -> dict:
    name, output = f"andaaz-{event['execution']}", f"{files.run}/transcript.json"
    if files.read(output) is not None:  # a retry does not pay for the same speech again
        return {"jobName": name, "status": "COMPLETED"}
    try:
        client.start_transcription_job(**job_params(name, files.bucket, files.base, output, event["languages"]))
    except ClientError as exc:
        if exc.response["Error"]["Code"] != "ConflictException":  # a retry of a job that already started
            raise
    return {"jobName": name, "status": "IN_PROGRESS"}


def transcribe_check(event: dict, client) -> dict:
    name = event["transcribe"]["jobName"]
    job = client.get_transcription_job(TranscriptionJobName=name)["TranscriptionJob"]
    status = job["TranscriptionJobStatus"]
    if status == "FAILED":
        raise RuntimeError(f"Transcribe failed: {job.get('FailureReason', 'unknown')}")
    return {"jobName": name, "status": status}


def habits(store: RecipeStore, sub: str):
    """Looks up what this cook's vague words usually mean."""
    known = {item["SK"]: item["samples"] for item in store._list_prefix(sub, "CAL#")}
    return lambda quote, name: corrections.usual(known.get(corrections.habit_key(quote, name), []))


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


def publish(event: dict, table, files: stages.Files) -> dict:
    timeline = stages.load_timeline(files)
    _update(table, event, "SET #s = :ready, recipe = :recipe, version = version + :one "
            "REMOVE startPending, stage, failure, edits, revision, editKeys", {},  # a new reading starts without old corrections
            {":ready": "READY", ":one": 1, ":recipe": TimelineView(timeline).recipe().model_dump_json()})
    return {"status": "READY"}


def _reason(error: dict) -> str:
    """Our own words if we turned the video down, otherwise only the kind of error."""
    if error.get("Error") == "Rejected":
        try:
            return str(json.loads(error["Cause"])["errorMessage"])
        except (KeyError, TypeError, ValueError):
            pass
    return str(error.get("Error") or "unknown")


def mark_failed(event: dict, table) -> dict:
    _update(table, event, "SET #s = :failed, failure = :why REMOVE startPending, stage", {},
            {":failed": "FAILED", ":why": _reason(event.get("error") or {})[:200]})
    return {"status": "FAILED"}


def _stage(event: dict, table, stage: str) -> None:
    _update(table, event, "SET stage = :stage", {}, {":stage": stage})


# What the waiting screen shows while a stage runs.
STAGES = {"resolve": "UNDERSTAND", "measure": "MEASURE", "compose": "COMPOSE"}


# Lambda entry points ---------------------------------------------------------------

def _aws(service: str):
    import boto3
    from botocore.config import Config

    return boto3.client(service, config=Config(max_pool_connections=16))


def _table():
    import boto3

    return boto3.resource("dynamodb").Table(os.environ["TABLE"])


def _files(event: dict) -> stages.Files:
    return stages.Files(_aws("s3"), os.environ["MEDIA_BUCKET"], event)


def handle_transcribe_start(event, context):
    _stage(event, _table(), "TRANSCRIBE")
    return transcribe_start(event, _aws("transcribe"), _files(event))


def handle_transcribe_check(event, context):
    return transcribe_check(event, _aws("transcribe"))


def handle_engine(event, context):
    """One function per stage, all from this handler. STAGE says which."""
    name = os.environ["STAGE"]
    run = stages.Run(_files(event), event, clock(context.get_remaining_time_in_millis))
    if name in STAGES:
        _stage(event, _table(), STAGES[name])
    if name == "measure":
        store = RecipeStore(_table())
        run.measures, run.usual = store.measures(event["sub"]), habits(store, event["sub"])
    result = stages.ORDER[name](run)
    return {"cost_usd": result["cost_usd"], "seconds": result["seconds"]}


def handle_publish(event, context):
    return publish(event, _table(), _files(event))


def handle_mark_failed(event, context):
    return mark_failed(event, _table())
