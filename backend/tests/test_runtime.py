from andaaz import runtime
from tests.kitchen import FakeModels, kitchen
from tests.test_engine_stages import GOOD, WORDS


def test_agentcore_entrypoint_runs_the_whole_engine(monkeypatch):
    monkeypatch.setenv("MEDIA_BUCKET", "bucket")
    event, s3 = kitchen(words=WORDS)
    recipe = runtime.run(event, s3, models=FakeModels(**GOOD))
    assert recipe["title"] == "Halwa" and {i["name"] for i in recipe["ingredients"]} == {"ghee", "sugar"}
