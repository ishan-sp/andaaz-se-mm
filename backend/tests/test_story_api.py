import json

import pytest

from andaaz import sample
from andaaz.engine.view import TimelineView
from tests.test_api import BUCKET, api, create, make_ready  # noqa: F401  (api is a fixture)


@pytest.fixture
def ready(api):  # noqa: F811
    request, table, s3, _ = api
    rid, _ = create(api)
    make_ready(table, rid)
    tl = sample.timeline()
    table.update_item(Key={"PK": "USER#user-a", "SK": f"RECIPE#{rid}"}, UpdateExpression="SET recipe = :r",
                      ExpressionAttributeValues={":r": TimelineView(tl).recipe().model_dump_json()})
    s3.put_object(Bucket=BUCKET, Key=f"work/user-a/{rid}/timeline.json", Body=tl.model_dump_json().encode())

    def send(version, key, action, **extra):
        return request("POST /recipes/{id}/edits", rid, {"version": version, "key": key, "action": action, **extra})

    return request, table, s3, rid, send


def story(ready):
    return ready[0]("GET /recipes/{id}/story", ready[3])[1]


def question(s, kind):
    return next(q for q in s["questions"] if q["kind"] == kind)


def test_the_story_has_signed_media_under_the_owners_prefix(ready):
    s = story(ready)
    assert s["version"] == 0 and f"work/user-a/{ready[3]}/proxy.mp4" in s["media"]["video"]
    frames = {f"{t:g}" for a in s["additions"] for t in a["frames"]} | {f"{x['frame']:g}" for x in s["steps"] + s["waiting"]}
    assert frames == set(s["media"]["frames"])


def test_another_person_sees_and_changes_nothing(ready):
    request, *_, rid, _ = ready
    edit = {"version": 0, "key": "key-00001", "action": "undo"}
    assert request("GET /recipes/{id}/story", rid, sub="user-b")[0] == 404
    assert request("POST /recipes/{id}/edits", rid, edit, sub="user-b")[0] == 404


def test_answer_undo_redo_and_restore(ready):
    *_, send = ready
    q = question(story(ready), "which_amount")
    reply = {"questionId": q["id"], "low": 0.75, "unit": "Cup"}
    status, s = send(0, "key-00001", "answer", answer=reply)
    sugar = next(a for a in s["additions"] if a["name"] == "sugar")
    assert status == 200 and sugar["amount"] == {"low": 0.75, "high": 0.75, "unit": "cup"} and s["version"] == 1
    assert story(ready) == s  # what was returned is what was stored
    _, s = send(1, "key-00002", "undo")
    assert question(s, "which_amount") == q and s["history"]["can_redo"]
    _, s = send(2, "key-00003", "redo")
    assert next(a for a in s["additions"] if a["name"] == "sugar")["source"] == "confirmed"
    _, s = send(3, "key-00004", "restore", revision=0)
    assert s["history"]["applied"] == 0 and question(s, "which_amount")


def test_the_same_change_sent_twice_counts_once(ready):
    *_, send = ready
    q = question(story(ready), "was_it_added")
    first = send(0, "key-00001", "answer", answer={"questionId": q["id"], "choice": "No"})
    again = send(0, "key-00001", "answer", answer={"questionId": q["id"], "choice": "No"})
    for _, data in (first, again):
        del data["media"]  # links are signed again for every reply
    assert first == again and first[1]["version"] == 1


def test_a_stale_change_is_refused_with_the_latest_version(ready):
    *_, send = ready
    send(0, "key-00001", "answer", answer={"questionId": question(story(ready), "was_it_added")["id"], "choice": "No"})
    status, data = send(0, "key-00002", "undo")
    assert status == 409 and data["story"]["version"] == 1 and "another device" in data["message"]


@pytest.mark.parametrize("extra", [
    {"action": "answer"}, {"action": "restore"}, {"action": "restore", "revision": 9}, {"action": "explode"},
    {"action": "correct", "correction": {"op": "reject", "item_id": "i99"}},
    {"action": "correct", "correction": {"op": "set_amount", "item_id": "i1", "low": 5, "high": 5, "unit": "minutes"}},
    {"action": "correct", "correction": {"op": "set_amount", "item_id": "i1", "low": 5, "high": 1, "unit": "cup"}},
    {"action": "correct", "correction": {"op": "add", "name": "salt", "start": 1, "end": 9999}}])
def test_bad_changes_are_refused_and_save_nothing(ready, extra):
    *_, send = ready
    status, data = send(0, "key-00001", **extra)
    assert status == 400 and data["message"] and story(ready)["version"] == 0


def test_an_expired_recording_can_be_read_but_not_changed(ready):
    _, _, s3, rid, send = ready
    s3.delete_object(Bucket=BUCKET, Key=f"work/user-a/{rid}/timeline.json")
    s = story(ready)
    assert "no longer kept" in s["read_only"] and s["ingredients"] and s["steps"] and s["media"]["video"] is None
    assert send(0, "key-00001", "undo")[0] == 410


def test_a_recipe_from_an_older_engine_still_plays_and_can_be_read_again(ready):
    request, _, s3, rid, _ = ready
    assert request("POST /recipes/{id}/process", rid)[0] == 409  # a current recipe is never paid for twice
    s3.delete_object(Bucket=BUCKET, Key=f"work/user-a/{rid}/timeline.json")
    s3.put_object(Bucket=BUCKET, Key=f"work/user-a/{rid}/proxy.mp4", Body=b"video")
    s = story(ready)
    assert f"work/user-a/{rid}/proxy.mp4" in s["media"]["video"] and s["reread"] and "earlier version" in s["read_only"]
    assert request("POST /recipes/{id}/process", rid)[0] == 202
    assert request("POST /recipes/{id}/process", rid)[0] == 409


def test_a_recipe_the_engine_would_read_better_now_offers_it(ready):
    request, table, s3, rid, send = ready
    key = f"work/user-a/{rid}/timeline.json"
    old = json.loads(s3.get_object(Bucket=BUCKET, Key=key)["Body"].read()) | {"schema_version": 2}
    s3.put_object(Bucket=BUCKET, Key=key, Body=json.dumps(old).encode())
    s = story(ready)
    assert s["reread"] and not s["read_only"] and "start over" in s["notes"][0]  # it still works as before until then
    assert request("POST /recipes/{id}/process", rid)[0] == 202


def test_answers_teach_what_her_words_mean(ready):
    _, table, *_, send = ready
    q = next(x for x in story(ready)["questions"] if "cardamom" in x["prompt"])
    send(0, "key-00001", "answer", answer={"questionId": q["id"], "low": 1, "unit": "pinch"})
    rows = [i for i in table.scan()["Items"] if i["SK"].startswith("CAL#")]
    assert len(rows) == 1 and rows[0]["SK"] == "CAL#nahi-thoda-sa-elaichi#cardamom" and rows[0]["PK"] == "USER#user-a"


def test_how_it_was_made_is_the_owners_alone_and_old_recipes_still_show_something(ready):
    request, _, s3, rid, _ = ready
    from andaaz.engine import making
    from tests.kitchen import jpeg
    prefix = f"work/user-a/{rid}"
    for t in range(0, sample.SECONDS * 1000, 500):
        s3.put_object(Bucket=BUCKET, Key=f"{prefix}/frames/{t:09d}.jpg", Body=jpeg())
    status, made = request("GET /recipes/{id}/making", rid)
    assert status == 200 and not made["recorded"] and made["calls"] == [] and made["pairs"]
    assert made["image"].startswith("data:image/jpeg;base64,") and len(made["frames"]["times"]) <= 96
    s3.put_object(Bucket=BUCKET, Key=f"{prefix}/making.json", Body=json.dumps({"recorded": True, "version": making.VERSION}).encode())
    made = request("GET /recipes/{id}/making", rid)[1]
    assert made["recorded"] and f"{prefix}/making.jpg" in made["image"]
    assert request("GET /recipes/{id}/making", rid, sub="user-b")[0] == 404


def test_the_old_answers_route_goes_through_the_same_code(ready):
    request, *_, rid, _ = ready
    q = next(x for x in story(ready)["questions"] if "cardamom" in x["prompt"])
    status, data = request("POST /recipes/{id}/answers", rid,
                           {"questionId": q["id"], "low": 1, "high": 2, "unit": "pinch", "version": 0})
    assert status == 200 and data["version"] == 1 and "1–2 pinches cardamom" in json.dumps(data, ensure_ascii=False)
    assert story(ready)["history"]["entries"][0]["text"] == "cardamom: 1–2 pinches"


def test_a_plain_failure_reason_reaches_the_screen(api):  # noqa: F811
    request, table, *_ = api
    rid, _ = create(api)
    for failure, shown in (("This file has no video in it.", True), ("RuntimeError", False)):
        table.update_item(Key={"PK": "USER#user-a", "SK": f"RECIPE#{rid}"},
                          UpdateExpression="SET #s = :f, failure = :w", ExpressionAttributeNames={"#s": "status"},
                          ExpressionAttributeValues={":f": "FAILED", ":w": failure})
        assert ("reason" in request("GET /recipes/{id}", rid)[1]) is shown


def test_the_box_fixes_without_a_model_and_counts_paid_questions(ready, monkeypatch):
    from andaaz.api import handler
    from andaaz.engine.assistant import RawReply

    request, table, _, rid, send = ready
    made = []

    class Stub:
        def ask(self, *args, **kwargs):
            made.append(args)
            return RawReply(kind="answer", text="Yes, butter works.")

    monkeypatch.setattr(handler, "question_models", Stub)
    monkeypatch.setattr(handler, "MAX_ASKS", 1)

    def ask(text, sub="user-a"):
        return request("POST /recipes/{id}/ask", rid, {"text": text, "at": 3}, sub=sub)

    status, reply = ask("sugar was 2 tbsp")
    assert status == 200 and not made
    assert send(0, "key-00001", "correct", correction=reply["change"])[0] == 200
    assert ask("can I use butter?")[1] == {"kind": "answer", "text": "Yes, butter works.", "source": "kitchen", "moments": []}
    assert ask("and oil?")[0] == 429 and len(made) == 1
    assert ask("sugar?", sub="user-b")[0] == 404 and ask("")[0] == 400


def test_a_failed_question_is_a_plain_message(ready, monkeypatch):
    from andaaz.api import handler

    def broken():
        raise RuntimeError("secret detail")

    monkeypatch.setattr(handler, "question_models", broken)
    status, data = ready[0]("POST /recipes/{id}/ask", ready[3], {"text": "can I use oil?"})
    assert status == 503 and "secret" not in data["message"]
