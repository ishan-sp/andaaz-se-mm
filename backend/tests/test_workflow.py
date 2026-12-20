import json
from decimal import Decimal
from types import SimpleNamespace

import boto3
import pytest
from botocore.exceptions import ClientError
from moto import mock_aws

from andaaz import workflow
from andaaz.api.store import RecipeStore
from andaaz.contracts import Quantity, Recipe
from andaaz.engine import corrections, stages
from andaaz.engine.contracts import Item, Timeline, WrittenStep
from tests.kitchen import RID, SUB, kitchen

KEY = {"PK": f"USER#{SUB}", "SK": f"RECIPE#{RID}"}


class FakeTranscribe:
    def __init__(self, status="IN_PROGRESS", conflict=False):
        self.params, self.status, self.conflict = None, status, conflict

    def start_transcription_job(self, **params):
        self.params = params
        if self.conflict:
            raise ClientError({"Error": {"Code": "ConflictException", "Message": "exists"}}, "StartTranscriptionJob")

    def get_transcription_job(self, TranscriptionJobName):
        return {"TranscriptionJob": {"TranscriptionJobStatus": self.status, "FailureReason": "bad audio"}}


@pytest.fixture
def world():
    event, s3 = kitchen()
    return event, stages.Files(s3, "bucket", event)


def test_transcribe_start_names_the_job_after_the_execution(world):
    event, files = world
    client = FakeTranscribe()
    assert workflow.transcribe_start(event, client, files) == {"jobName": "andaaz-r-1-abc", "status": "IN_PROGRESS"}
    assert client.params["TranscriptionJobName"] == "andaaz-r-1-abc"
    assert client.params["OutputKey"] == f"work/{SUB}/{RID}/{files.run}/transcript.json"


def test_transcribe_start_is_safe_to_retry(world):
    event, files = world
    assert workflow.transcribe_start(event, FakeTranscribe(conflict=True), files)["status"] == "IN_PROGRESS"
    files.write(f"{files.run}/transcript.json", b"{}")
    client = FakeTranscribe()
    assert workflow.transcribe_start(event, client, files)["status"] == "COMPLETED" and client.params is None


def test_transcribe_check_reports_status_and_raises_on_failure(world):
    event = {**world[0], "transcribe": {"jobName": "j"}}
    assert workflow.transcribe_check(event, FakeTranscribe("COMPLETED")) == {"jobName": "j", "status": "COMPLETED"}
    with pytest.raises(RuntimeError, match="bad audio"):
        workflow.transcribe_check(event, FakeTranscribe("FAILED"))


@pytest.fixture
def table():
    with mock_aws():
        db = boto3.resource("dynamodb", region_name="ap-south-1")
        t = db.create_table(TableName="t", KeySchema=[{"AttributeName": "PK", "KeyType": "HASH"},
                                                      {"AttributeName": "SK", "KeyType": "RANGE"}],
                            AttributeDefinitions=[{"AttributeName": "PK", "AttributeType": "S"},
                                                  {"AttributeName": "SK", "AttributeType": "S"}],
                            BillingMode="PAY_PER_REQUEST")
        t.put_item(Item={**KEY, "status": "PROCESSING", "version": 0, "attempt": "abc", "title": "Halwa",
                         "languages": ["hi-IN"]})
        yield t


def item(table):
    return table.get_item(Key=KEY).get("Item")


@pytest.fixture
def done(world):
    event, files = world
    files.write("timeline.json", Timeline(
        title="Halwa", duration=20, mode="full", items=[Item(id="i1", group="unseen", name="ghee", start=1, end=2)],
        steps=[WrittenStep(id="s1", text="Add {item:i1}.", start=0, end=5)]).model_dump_json().encode())
    return event, files


def test_publish_stores_the_recipe_the_api_reads(table, done):
    event, files = done
    workflow.publish(event, table, files)
    stored = item(table)
    assert stored["status"] == "READY" and stored["version"] == 1 and "startPending" not in stored and "edits" not in stored
    recipe = Recipe.model_validate_json(stored["recipe"])
    assert recipe.steps[0].instruction == "Add ghee." and recipe.ingredients[0].cue_id == "i1"


def test_publish_does_not_bring_back_a_deleted_recipe(table, done):
    table.delete_item(Key=KEY)
    workflow.publish(done[0], table, done[1])
    assert item(table) is None


@pytest.mark.parametrize("change,value", [("deleting", True), ("attempt", "new")])
def test_publish_leaves_a_deleted_or_restarted_recipe_alone(table, done, change, value):
    table.update_item(Key=KEY, UpdateExpression="SET #c = :v", ExpressionAttributeNames={"#c": change},
                      ExpressionAttributeValues={":v": value})
    workflow.publish(done[0], table, done[1])
    assert item(table)["status"] == "PROCESSING"


def test_mark_failed_unlocks_the_recipe_for_another_try(table, world):
    workflow.mark_failed({**world[0], "error": {"Error": "RuntimeError", "Cause": "secret " * 100}}, table)
    stored = item(table)
    assert stored["status"] == "FAILED" and stored["failure"] == "RuntimeError" and "startPending" not in stored


def test_mark_failed_keeps_the_plain_reason_when_we_turn_a_video_down(table, world):
    cause = json.dumps({"errorMessage": "This file has no video in it.", "errorType": "Rejected"})
    workflow.mark_failed({**world[0], "error": {"Error": "Rejected", "Cause": cause}}, table)
    assert item(table)["failure"] == "This file has no video in it."


def test_mark_failed_leaves_a_deleted_recipe_deleted(table, world):
    table.delete_item(Key=KEY)
    workflow.mark_failed({**world[0], "error": {}}, table)
    assert item(table) is None


def test_measure_gets_only_the_owners_measures_and_habits(table, world, monkeypatch):
    event, files = world
    store = RecipeStore(table)
    store.save_measure(SUB, "katori", 150)
    store.save_measure("other-user", "spoon", 20)
    for low in (1, 2):
        corrections.learn(table, SUB, "thoda sa", "ghee", Quantity(source="confirmed", low=low, high=3, unit="tbsp"))
        corrections.learn(table, "other-user", "itna", "milk", Quantity(source="confirmed", low=9, high=9, unit="cup"))
    seen = {}

    def stage(run):
        seen.update(measures=run.measures, ghee=run.usual("thoda sa", "ghee"), milk=run.usual("itna", "milk"))
        return {"cost_usd": 0.1, "seconds": 1, "items": ["not passed on"]}

    monkeypatch.setitem(stages.ORDER, "measure", stage)
    monkeypatch.setenv("STAGE", "measure")
    monkeypatch.setattr(workflow, "_table", lambda: table)
    monkeypatch.setattr(workflow, "_files", lambda e: files)
    out = workflow.handle_engine(event, SimpleNamespace(get_remaining_time_in_millis=lambda: 600000))
    assert out == {"cost_usd": 0.1, "seconds": 1}
    assert seen["measures"] == {"katori": 150} and seen["ghee"].low == 1.5 and seen["milk"] is None
    assert isinstance(table.get_item(Key={"PK": f"USER#{SUB}", "SK": "CAL#thoda-sa#ghee"})["Item"]["samples"][0]["low"],
                      Decimal)


def test_only_confirmed_amounts_are_learned(table):
    with pytest.raises(corrections.CorrectionError):
        corrections.learn(table, SUB, "thoda sa", "ghee", Quantity(source="seen", low=1, high=2, unit="tbsp"))


def test_screen_progress_moves_when_resolving_starts(table, world, monkeypatch):
    event, files = world
    monkeypatch.setitem(stages.ORDER, "resolve", lambda run: {"cost_usd": 0, "seconds": 0})
    monkeypatch.setenv("STAGE", "resolve")
    monkeypatch.setattr(workflow, "_table", lambda: table)
    monkeypatch.setattr(workflow, "_files", lambda e: files)
    workflow.handle_engine(event, SimpleNamespace(get_remaining_time_in_millis=lambda: 600000))
    assert item(table)["stage"] == "UNDERSTAND"
