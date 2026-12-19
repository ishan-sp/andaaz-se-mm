import base64
from io import BytesIO
import json
from unittest.mock import Mock

import boto3
import pytest
from botocore.exceptions import ClientError, ReadTimeoutError
from moto import mock_aws
from PIL import Image

from andaaz.agents import coach
from andaaz.api import handler
from andaaz.api.handler import dispatch
from andaaz.api.store import RecipeStore

BUCKET = "andaaz-api-test"
STATE_MACHINE = "arn:aws:states:ap-south-1:123456789012:stateMachine:andaaz"
RECIPE = {
    "title": "Halwa",
    "ingredients": [{"name": "ghee", "quantity": {"source": "unknown"}, "cue_id": "ghee"}],
    "steps": [{"id": "stir", "instruction": "Stir", "start": 1, "end": 3, "reference_frame": 2}],
    "questions": [{"id": "q-ghee", "cue_id": "ghee", "prompt": "How much?", "start": 1, "end": 2}],
}


@pytest.fixture
def api():
    with mock_aws():
        session = boto3.Session(region_name="ap-south-1")
        table = session.resource("dynamodb").create_table(
            TableName="andaaz",
            KeySchema=[{"AttributeName": "PK", "KeyType": "HASH"}, {"AttributeName": "SK", "KeyType": "RANGE"}],
            AttributeDefinitions=[{"AttributeName": key, "AttributeType": "S"} for key in ("PK", "SK")],
            BillingMode="PAY_PER_REQUEST",
        )
        s3 = session.client("s3")
        s3.create_bucket(Bucket=BUCKET, CreateBucketConfiguration={"LocationConstraint": "ap-south-1"})
        sfn = Mock()
        store = RecipeStore(table)

        def request(route, recipe_id=None, body=None, sub="user-a"):
            event = {
                "routeKey": route,
                "pathParameters": {"name" if "{name}" in route else "id": recipe_id},
                "requestContext": {"authorizer": {"jwt": {"claims": {"sub": sub}}}},
                "body": json.dumps(body) if body is not None else None,
            }
            response = dispatch(event, store, s3, BUCKET, sfn, STATE_MACHINE)
            return response["statusCode"], json.loads(response["body"]) if response["body"] else None

        yield request, table, s3, sfn


def create(api):
    request, _, s3, _ = api
    status, data = request("POST /recipes", body={"title": "Halwa", "languages": ["hi-IN", "en-IN"], "consent": True})
    assert status == 201
    recipe_id = data["recipeId"]
    s3.put_object(Bucket=BUCKET, Key=f"raw/user-a/{recipe_id}/source", Body=b"test", ContentType="video/mp4")
    return recipe_id, data["upload"]


def picture(colour):
    out = BytesIO()
    Image.new("RGB", (8, 8), colour).save(out, "JPEG")
    return out.getvalue()


def make_ready(table, recipe_id):
    table.update_item(
        Key={"PK": "USER#user-a", "SK": f"RECIPE#{recipe_id}"},
        UpdateExpression="SET #status = :ready, recipe = :recipe",
        ExpressionAttributeNames={"#status": "status"},
        ExpressionAttributeValues={":ready": "READY", ":recipe": json.dumps(RECIPE)},
    )


def test_create_requires_explicit_consent(api):
    request, table, _, _ = api
    for consent in (False, "true", 1):
        status, _ = request("POST /recipes", body={"title": "Halwa", "languages": ["hi-IN"], "consent": consent})
        assert status == 400
    assert table.scan()["Count"] == 0


def test_upload_policy_is_scoped_to_the_authenticated_user(api):
    _, table, _, _ = api
    recipe_id, upload = create(api)
    policy = json.loads(base64.b64decode(upload["fields"]["policy"]))
    assert upload["fields"]["key"] == f"raw/user-a/{recipe_id}/source"
    assert ["starts-with", "$Content-Type", "video/"] in policy["conditions"]
    assert ["content-length-range", 1, 1_073_741_824] in policy["conditions"]
    item = table.get_item(Key={"PK": "USER#user-a", "SK": f"RECIPE#{recipe_id}"})["Item"]
    assert item["consentedAt"]


def test_another_user_cannot_read_or_modify_a_recipe(api):
    request, _, _, sfn = api
    recipe_id, _ = create(api)
    assert request("GET /recipes/{id}", recipe_id, sub="user-b")[0] == 404
    assert request("POST /recipes/{id}/process", recipe_id, sub="user-b")[0] == 404
    assert request("DELETE /recipes/{id}", recipe_id, sub="user-b")[0] == 404
    assert request("GET /recipes", sub="user-b")[1] == {"recipes": []}
    sfn.start_execution.assert_not_called()


def test_second_process_request_cannot_start_another_job(api):
    request, _, _, sfn = api
    recipe_id, _ = create(api)
    assert request("POST /recipes/{id}/process", recipe_id)[0] == 202
    assert request("POST /recipes/{id}/process", recipe_id)[0] == 409
    sfn.start_execution.assert_called_once()
    payload = json.loads(sfn.start_execution.call_args.kwargs["input"])
    assert payload == {"sub": "user-a", "recipeId": recipe_id, "title": "Halwa", "languages": ["hi-IN", "en-IN"]}


def test_ambiguous_start_can_retry_the_same_execution(api):
    request, _, _, sfn = api
    recipe_id, _ = create(api)
    sfn.start_execution.side_effect = [ReadTimeoutError(endpoint_url="test"), {}]
    assert request("POST /recipes/{id}/process", recipe_id)[0] == 503
    assert request("POST /recipes/{id}/process", recipe_id)[0] == 202
    first, second = sfn.start_execution.call_args_list
    assert first == second


def test_rejected_start_leaves_recipe_retryable(api):
    request, _, _, sfn = api
    recipe_id, _ = create(api)
    denied = ClientError({
        "Error": {"Code": "AccessDeniedException", "Message": "denied"},
        "ResponseMetadata": {"HTTPStatusCode": 403},
    }, "StartExecution")
    sfn.start_execution.side_effect = [denied, {}]
    assert request("POST /recipes/{id}/process", recipe_id)[0] == 503
    assert request("GET /recipes/{id}", recipe_id)[1]["status"] == "FAILED"
    assert request("POST /recipes/{id}/process", recipe_id)[0] == 202
    first, second = sfn.start_execution.call_args_list
    assert first.kwargs["name"] != second.kwargs["name"]


def test_sixth_process_request_hits_daily_limit(api):
    request, _, _, sfn = api
    for _ in range(5):
        recipe_id, _ = create(api)
        assert request("POST /recipes/{id}/process", recipe_id)[0] == 202
    recipe_id, _ = create(api)
    assert request("POST /recipes/{id}/process", recipe_id)[0] == 429
    assert request("GET /recipes/{id}", recipe_id)[1]["status"] == "CREATED"
    assert sfn.start_execution.call_count == 5


def test_delete_waits_for_active_processing_to_stop(api):
    request, _, s3, _ = api
    recipe_id, _ = create(api)
    assert request("POST /recipes/{id}/process", recipe_id)[0] == 202
    assert request("DELETE /recipes/{id}", recipe_id)[0] == 409
    assert s3.list_objects_v2(Bucket=BUCKET)["KeyCount"] == 1


def test_answers_require_current_version_and_confirm_the_quantity(api):
    request, table, _, _ = api
    recipe_id, _ = create(api)
    make_ready(table, recipe_id)
    body = {"questionId": "q-ghee", "low": 1, "high": 2, "unit": "tsp", "version": 0}
    route = "POST /recipes/{id}/answers"
    status, data = request(route, recipe_id, body)
    assert status == 200 and data["version"] == 1
    assert data["recipe"]["questions"] == []
    quantity = data["recipe"]["ingredients"][0]["quantity"]
    assert quantity == {"source": "confirmed", "low": 1, "high": 2, "unit": "tsp"}
    assert request(route, recipe_id, body)[0] == 409


def test_ready_recipe_signs_media_under_its_own_prefix(api):
    request, table, _, _ = api
    recipe_id, _ = create(api)
    make_ready(table, recipe_id)
    status, data = request("GET /recipes/{id}", recipe_id)
    assert status == 200
    prefix = f"/work/user-a/{recipe_id}/"
    assert prefix + "proxy.mp4" in data["proxyUrl"]
    assert prefix + "frames/000002000.jpg" in data["frameUrls"]["stir"]


def test_delete_removes_only_this_recipes_uploads_and_item(api):
    request, _, s3, _ = api
    recipe_id, _ = create(api)
    s3.put_object(Bucket=BUCKET, Key=f"work/user-a/{recipe_id}/proxy.mp4", Body=b"test")
    s3.put_object(Bucket=BUCKET, Key=f"work/user-b/{recipe_id}/proxy.mp4", Body=b"test")
    assert request("DELETE /recipes/{id}", recipe_id)[0] == 204
    assert request("GET /recipes/{id}", recipe_id)[0] == 404
    keys = [obj["Key"] for obj in s3.list_objects_v2(Bucket=BUCKET)["Contents"]]
    assert keys == [f"work/user-b/{recipe_id}/proxy.mp4"]


def test_calibrated_measures_are_private_and_updatable(api):
    request, _, _, _ = api
    route = "PUT /measures/{name}"
    assert request(route, "katori", {"millilitres": 150})[0] == 200
    assert request(route, "katori", {"millilitres": 180})[0] == 200
    assert request(route, "spoon", {"millilitres": 0})[0] == 400
    assert request("GET /measures")[1] == {"measures": {"katori": 180}}
    assert request("GET /measures", sub="user-b")[1] == {"measures": {}}


def test_coach_compares_only_the_owners_reference_and_does_not_store_the_photo(api, monkeypatch):
    request, table, s3, _ = api
    recipe_id, _ = create(api)
    make_ready(table, recipe_id)
    key = {"PK": "USER#user-a", "SK": f"RECIPE#{recipe_id}"}
    payload = json.loads(table.get_item(Key=key)["Item"]["recipe"])
    payload["steps"][0]["look_for"] = "Carrots look orange and soft."
    table.update_item(Key=key, UpdateExpression="SET recipe = :r",
                      ExpressionAttributeValues={":r": json.dumps(payload)})
    body = {"stepId": "stir", "imageBase64": base64.b64encode(picture("blue")).decode()}
    route = "POST /recipes/{id}/coach"
    assert request(route, recipe_id, body)[1]["verdict"] == "cannot_tell"  # her video is gone
    for t in range(0, 2500, 500):
        s3.put_object(Bucket=BUCKET, Key=f"work/user-a/{recipe_id}/frames/{t:09d}.jpg", Body=picture("orange"))
    asked = []

    class Stub:
        def __init__(self, cap, seconds_left):
            assert cap <= 0.05

        def ask(self, role, system, prompt, schema, **kwargs):
            asked.append(prompt)
            assert kwargs["max_tokens"] >= 1000  # 300 cut off real answers that began with an explanation
            return schema(comparable=True, closest=2, colour="paler", moisture="wetter")

    monkeypatch.setattr(handler, "Models", Stub)
    assert request(route, recipe_id, body, sub="user-b")[0] == 404
    assert request(route, recipe_id, {**body, "imageBase64": "invalid"})[0] == 400
    reply = request(route, recipe_id, body)[1]
    assert reply["verdict"] == "not_yet" and "earlier in this step" in reply["advice"] and "orange and soft" in reply["advice"]
    assert reply["match"] == 0.5 and f"work/user-a/{recipe_id}/frames/000000500.jpg" in reply["matchUrl"]
    assert "orange and soft" in asked[0][0]["text"] and len(asked) == 1
    assert s3.list_objects_v2(Bucket=BUCKET)["KeyCount"] == 6  # the photo is not among them


@pytest.mark.parametrize("seen,verdict,says", [
    ({}, "ready", "looks like hers"), ({"colour": "darker"}, "past", "Lower the flame"), ({"moisture": "drier"}, "past", "drier"),
    ({"colour": "darker", "moisture": "wetter"}, "not_yet", "darker and wetter"), ({"comparable": False}, "cannot_tell", "straight above")])
def test_code_decides_what_a_difference_means(seen, verdict, says):
    r = coach.judge(coach.Comparison(**{"comparable": True, "closest": 9} | seen), [float(t) for t in range(9)], None, "Low flame")
    assert r.verdict == verdict and says in r.advice and r.match is None


def test_a_pan_like_her_first_frame_is_never_ready():
    """A real model once called a pan with only ghee the same as one full of carrots."""
    times = [float(t) for t in range(9)]
    r = coach.judge(coach.Comparison(comparable=True, closest=1), times, None, None)
    assert r.verdict == "not_yet" and r.match == 0 and "earlier" in r.advice


def test_her_frames_end_where_she_moved_on():
    assert coach.her_frames(40, 60)[0] == 40 and coach.her_frames(40, 60)[-1] == 60 and len(coach.her_frames(40, 60)) == 9
    assert coach.her_frames(0, 0) == [0] and coach.her_frames(59, 60)[0] == 52
