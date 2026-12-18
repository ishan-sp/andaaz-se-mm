import json
import shutil
import threading
import time
from http.server import ThreadingHTTPServer
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import pytest

from andaaz import local

pytestmark = pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg not installed")
WEB = "http://127.0.0.1:5180"


@pytest.fixture(scope="module")
def site(tmp_path_factory):
    home = tmp_path_factory.mktemp("local")
    server = ThreadingHTTPServer(("127.0.0.1", 0), None)
    app = local.Local(home, server.server_port)
    server.RequestHandlerClass = local.handler(app, WEB)
    threading.Thread(target=server.serve_forever, daemon=True).start()

    def call(method, path, body=None, headers=None):
        url = path if path.startswith("http") else f"http://127.0.0.1:{server.server_port}{path}"
        data = body if isinstance(body, bytes) else json.dumps(body).encode() if body is not None else None
        try:
            with urlopen(Request(url, data, headers or {}, method=method), timeout=20) as r:
                return r.status, r.read(), r.headers
        except HTTPError as exc:
            return exc.code, exc.read(), exc.headers

    yield call, app, home
    server.shutdown()
    app.aws.stop()


def test_the_practice_recipe_opens_and_its_video_can_be_jumped_into(site):
    call, *_ = site
    story = json.loads(call("GET", "/recipes/practice/story")[1])
    assert len(story["questions"]) == 7
    status, part, headers = call("GET", story["media"]["video"], headers={"Range": "bytes=100-199"})
    assert (status, len(part)) == (206, 100) and headers["Content-Range"].startswith("bytes 100-199/")
    assert all(call("GET", url)[0] == 200 for url in story["media"]["frames"].values())


def test_changes_survive_a_restart(site):
    call, app, home = site
    edit = {"version": 0, "key": "key-00001", "action": "correct",
            "correction": {"op": "set_amount", "item_id": "i1", "low": 4, "high": 4, "unit": "tbsp"}}
    assert call("POST", "/recipes/practice/edits", edit)[0] == 200
    rows = json.loads((home / "table.json").read_text(encoding="utf-8"))
    assert next(r for r in rows if r["SK"] == "RECIPE#practice")["version"] == 1


def test_an_upload_is_prepared_then_says_the_models_are_off(site):
    call, app, home = site
    draft = json.loads(call("POST", "/recipes", {"title": "Dal", "languages": ["hi-IN"], "consent": True})[1])
    video = (home / "practice.mp4").read_bytes()
    form = (b"--x\r\nContent-Disposition: form-data; name=\"key\"\r\n\r\nk\r\n--x\r\nContent-Disposition: form-data; "
            b"name=\"file\"; filename=\"a.mp4\"\r\nContent-Type: video/mp4\r\n\r\n" + video + b"\r\n--x--\r\n")
    assert call("POST", draft["upload"]["url"], form, {"Content-Type": "multipart/form-data; boundary=x"})[0] == 204
    assert app.s3.path(f"raw/{local.USER}/{draft['recipeId']}/source").read_bytes() == video
    assert call("POST", f"/recipes/{draft['recipeId']}/process")[0] == 202
    for _ in range(60):
        state = json.loads(call("GET", f"/recipes/{draft['recipeId']}")[1])
        if state["status"] == "FAILED":
            break
        time.sleep(0.5)
    assert "paid models are off" in state["reason"]
    assert app.s3.path(f"work/{local.USER}/{draft['recipeId']}/proxy.mp4").exists()


def test_other_sites_and_other_folders_are_refused(site):
    call, *_ = site
    assert call("GET", "/recipes", headers={"Origin": "https://evil.example"})[0] == 403
    assert call("GET", "/media/..%2F..%2Ftable.json")[0] == 404
    assert call("POST", "/upload/work/x", b"x")[0] == 403
