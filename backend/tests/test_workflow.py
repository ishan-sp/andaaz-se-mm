import json
from pathlib import Path

import boto3
import pytest
from botocore.exceptions import ClientError
from moto import mock_aws

from andaaz import pipeline, workflow
from andaaz.api.store import RecipeStore
from andaaz.contracts import Ingredient, Quantity, Recipe

SUB, RID = "u-1", "r-1"
EVENT = {"sub": SUB, "recipeId": RID, "title": "Halwa", "languages": ["hi-IN", "en-IN"],
         "execution": "r-1-abc", "prepared": {"duration": 8.7}}
FIXTURE = Path(__file__).parent / "fixtures" / "transcribe.json"


class FakeTranscribe:
    def __init__(self, status="IN_PROGRESS", conflict=False):
        self.params, self.status, self.conflict = None, status, conflict

    def start_transcription_job(self, **params):
        self.params = params
        if self.conflict:
            raise ClientError({"Error": {"Code": "ConflictException", "Message": "exists"}}, "StartTranscriptionJob")

    def get_transcription_job(self, TranscriptionJobName):
        return {"TranscriptionJob": {"TranscriptionJobStatus": self.status, "FailureReason": "bad audio"}}


def test_transcribe_start_names_the_job_after_the_execution():
    client = FakeTranscribe()
    out = workflow.transcribe_start(EVENT, client, "bucket")
    assert out == {"jobName": "andaaz-r-1-abc"}
    assert client.params["TranscriptionJobName"] == "andaaz-r-1-abc"
    assert client.params["OutputKey"] == f"work/{SUB}/{RID}/transcript.json"


def test_transcribe_start_is_safe_to_retry():
    assert workflow.transcribe_start(EVENT, FakeTranscribe(conflict=True), "bucket") == {"jobName": "andaaz-r-1-abc"}


def test_transcribe_check_reports_status_and_raises_on_failure():
    assert workflow.transcribe_check({**EVENT, "transcribe": {"jobName": "j"}}, FakeTranscribe("COMPLETED")) == {
        "jobName": "j", "status": "COMPLETED"}
    with pytest.raises(RuntimeError, match="bad audio"):
        workflow.transcribe_check({**EVENT, "transcribe": {"jobName": "j"}}, FakeTranscribe("FAILED"))


class FakeS3:
    def get_object(self, Bucket, Key):
        data = FIXTURE.read_bytes() if Key.endswith("transcript.json") else b"jpg:" + Key.encode()
        return {"Body": type("B", (), {"read": lambda self: data, "close": lambda self: None})()}


def test_understand_loads_words_and_frames_for_this_recipe(monkeypatch):
    seen = {}

    def fake_run(words, duration, frames, measures, title):
        seen.update(n=len(words), duration=duration, title=title, frame=frames(1.0), measures=measures)
        return Recipe(title=title, ingredients=[], steps=[])

    monkeypatch.setattr(pipeline, "run_agents", fake_run)
    out = workflow.understand(EVENT, FakeS3(), "bucket", {"katori": 180})
    assert seen == {"n": 27, "duration": 8.7, "title": "Halwa",
                     "frame": b"jpg:work/u-1/r-1/frames/000001000.jpg", "measures": {"katori": 180}}
    assert out["title"] == "Halwa"


def test_understand_fails_clearly_when_nobody_speaks(monkeypatch):
    class Silent(FakeS3):
        def get_object(self, Bucket, Key):
            data = json.dumps({"results": {"items": []}}).encode()
            return {"Body": type("B", (), {"read": lambda self: data, "close": lambda self: None})()}

    with pytest.raises(pipeline.NoSpeech):
        workflow.understand(EVENT, Silent(), "bucket")


@pytest.fixture
def table():
    with mock_aws():
        db = boto3.resource("dynamodb", region_name="ap-south-1")
        t = db.create_table(TableName="t", KeySchema=[{"AttributeName": "PK", "KeyType": "HASH"},
                                                      {"AttributeName": "SK", "KeyType": "RANGE"}],
                            AttributeDefinitions=[{"AttributeName": "PK", "AttributeType": "S"},
                                                  {"AttributeName": "SK", "AttributeType": "S"}],
                            BillingMode="PAY_PER_REQUEST")
        t.put_item(Item={"PK": f"USER#{SUB}", "SK": f"RECIPE#{RID}", "status": "PROCESSING", "version": 0,
                         "attempt": "abc", "title": "Halwa", "languages": ["hi-IN"]})
        yield t


def item(table):
    return table.get_item(Key={"PK": f"USER#{SUB}", "SK": f"RECIPE#{RID}"}).get("Item")


RECIPE = Recipe(title="Halwa", ingredients=[Ingredient(name="ghee", quantity=Quantity(source="unknown"))], steps=[])


def test_publish_stores_the_recipe_the_api_reads(table):
    workflow.publish({**EVENT, "recipe": RECIPE.model_dump(mode="json")}, table)
    stored = item(table)
    assert stored["status"] == "READY" and stored["version"] == 0 and "startPending" not in stored
    assert Recipe.model_validate_json(stored["recipe"]) == RECIPE


def test_understand_records_stage_and_passes_only_owners_measures(table, monkeypatch):
    store = RecipeStore(table)
    store.save_measure(SUB, "katori", 150)
    store.save_measure("other-user", "spoon", 20)
    monkeypatch.setattr(workflow, "_table", lambda: table)
    monkeypatch.setattr(workflow, "_aws", lambda service: FakeS3())
    monkeypatch.setenv("MEDIA_BUCKET", "bucket")

    def understand(event, s3, bucket, measures):
        assert measures == {"katori": 150}
        assert item(table)["stage"] == "UNDERSTAND"
        return RECIPE.model_dump()

    monkeypatch.setattr(workflow, "understand", understand)
    assert workflow.handle_understand(EVENT, None)["title"] == "Halwa"


def test_publish_does_not_bring_back_a_deleted_recipe(table):
    table.delete_item(Key={"PK": f"USER#{SUB}", "SK": f"RECIPE#{RID}"})
    workflow.publish({**EVENT, "recipe": RECIPE.model_dump(mode="json")}, table)
    assert item(table) is None


def test_publish_does_not_overwrite_a_recipe_being_deleted(table):
    table.update_item(Key={"PK": f"USER#{SUB}", "SK": f"RECIPE#{RID}"}, UpdateExpression="SET deleting = :y",
                      ExpressionAttributeValues={":y": True})
    workflow.publish({**EVENT, "recipe": RECIPE.model_dump(mode="json")}, table)
    assert item(table)["status"] == "PROCESSING"


def test_an_old_execution_cannot_publish_into_a_new_retry(table):
    table.update_item(Key={"PK": f"USER#{SUB}", "SK": f"RECIPE#{RID}"},
                      UpdateExpression="SET attempt = :attempt", ExpressionAttributeValues={":attempt": "new"})
    workflow.publish({**EVENT, "recipe": RECIPE.model_dump(mode="json")}, table)
    assert item(table)["status"] == "PROCESSING"


def test_mark_failed_unlocks_the_recipe_for_another_try(table):
    workflow.mark_failed({**EVENT, "error": {"Error": "RuntimeError", "Cause": "x" * 500}}, table)
    stored = item(table)
    assert stored["status"] == "FAILED" and "startPending" not in stored
    assert len(stored["failure"]) <= 200


def test_mark_failed_leaves_a_deleted_recipe_deleted(table):
    table.delete_item(Key={"PK": f"USER#{SUB}", "SK": f"RECIPE#{RID}"})
    workflow.mark_failed({**EVENT, "error": {}}, table)
    assert item(table) is None
