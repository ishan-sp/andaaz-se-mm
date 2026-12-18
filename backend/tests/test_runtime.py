from andaaz import pipeline, runtime
from andaaz.contracts import Recipe
from tests.test_workflow import EVENT, FakeS3


def test_agentcore_entrypoint_runs_the_same_step(monkeypatch):
    monkeypatch.setenv("MEDIA_BUCKET", "bucket")
    monkeypatch.setattr(pipeline, "run_agents", lambda *a: Recipe(title=a[4], ingredients=[], steps=[]))
    assert runtime.run(EVENT, FakeS3())["title"] == "Halwa"
