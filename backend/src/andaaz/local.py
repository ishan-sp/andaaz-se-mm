"""The whole app on this computer: no AWS, no cost.

    python -m andaaz.local

Runs the real API code over a local database and folder, and starts the web app. Paid models are never called, so a
new upload is prepared for real and then stops, unless it is the saved clip. Files stay in backend/.local, outside Git.
"""
import hashlib
import json
import logging
import os
import re
import shutil
import subprocess
import threading
import time
from email.parser import BytesParser
from email.policy import HTTP
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import quote, unquote, urlsplit

from botocore.exceptions import ClientError

from . import sample, workflow
from .api import handler as api
from .api.handler import RequestError, dispatch
from .api.store import RecipeStore
from .engine.contracts import Timeline
from .engine.view import TimelineView
from .media import Rejected, prepare

log = logging.getLogger("andaaz.local")
HOST, PORT, WEB_PORT = "127.0.0.1", 8787, 5180
HOME = Path(__file__).parents[2] / ".local"
USER = "local-user"
NO_MODELS = ("The video was prepared, but the paid models are off on this computer, so it can't be turned into a "
             "recipe here.")
ROUTES = [(m, re.compile("^" + re.sub(r"\{\w+\}", "([^/]+)", p) + "$"), f"{m} {p}") for m, p in [
    ("POST", "/recipes"), ("GET", "/recipes"), ("GET", "/measures"), ("PUT", "/measures/{name}"),
    ("GET", "/recipes/{id}"), ("DELETE", "/recipes/{id}"), ("GET", "/recipes/{id}/story"), ("GET", "/recipes/{id}/making"),
    ("POST", "/recipes/{id}/process"), ("POST", "/recipes/{id}/answers"), ("POST", "/recipes/{id}/edits"),
    ("POST", "/recipes/{id}/ask"),
    ("POST", "/recipes/{id}/coach")]]


def models_off():
    raise RequestError(503, "On this computer I can only find ingredients and change amounts, such as \"ghee was 3 "
                            "tbsp\". Other questions use a paid model, which is off.")


class Folder:
    """The few S3 calls the app makes, on a folder."""

    exceptions = SimpleNamespace(NoSuchKey=ClientError)

    def __init__(self, root: Path, origin: str):
        self.root, self.origin = root.resolve(), origin

    def path(self, key: str) -> Path:
        path = (self.root / key).resolve()
        if not path.is_relative_to(self.root):
            raise ValueError("outside the folder")
        return path

    def _need(self, key: str) -> Path:
        if not self.path(key).is_file():
            raise ClientError({"Error": {"Code": "NoSuchKey", "Message": key},
                               "ResponseMetadata": {"HTTPStatusCode": 404}}, "GetObject")
        return self.path(key)

    def head_object(self, Bucket, Key):
        return {"ContentLength": self._need(Key).stat().st_size}

    def get_object(self, Bucket, Key):
        return {"Body": self._need(Key).open("rb")}

    def put_object(self, Bucket, Key, Body):
        self.path(Key).parent.mkdir(parents=True, exist_ok=True)
        self.path(Key).write_bytes(Body)

    def generate_presigned_url(self, _, Params, ExpiresIn):
        return f"{self.origin}/media/{quote(Params['Key'])}"

    def generate_presigned_post(self, bucket, key, **_):
        return {"url": f"{self.origin}/upload/{quote(key)}", "fields": {"key": key, "Content-Type": "video/mp4"}}

    def get_paginator(self, _):
        def pages(Bucket, Prefix):
            base = self.path(Prefix)
            yield {"Contents": [{"Key": f.relative_to(self.root).as_posix()} for f in base.rglob("*") if f.is_file()]
                   if base.is_dir() else []}
        return SimpleNamespace(paginate=pages)

    def delete_objects(self, Bucket, Delete):
        for o in Delete["Objects"]:
            self.path(o["Key"]).unlink(missing_ok=True)
        return {}


class Machine:
    """Stands in for Step Functions: real preparation, then the saved result if this is the saved clip."""

    def __init__(self, table, s3: Folder):
        self.table, self.s3 = table, s3

    def start_execution(self, stateMachineArn, name, input):
        event = {**json.loads(input), "execution": name}
        threading.Thread(target=self.run, args=(event,), daemon=True).start()

    def run(self, event: dict) -> None:
        work = f"work/{event['sub']}/{event['recipeId']}"
        source = self.s3.path(f"raw/{event['sub']}/{event['recipeId']}/source")
        try:
            workflow._stage(event, self.table, "PREPARE")
            prepare(source, self.s3.path(work))
            saved = HOME / "clip"
            if not (saved / "source").exists() or _digest(source) != _digest(saved / "source"):
                raise Rejected(NO_MODELS)
            for stage in ("TRANSCRIBE", "UNDERSTAND", "MEASURE", "COMPOSE"):
                workflow._stage(event, self.table, stage)
                time.sleep(1)
            tl = Timeline.model_validate_json((saved / "timeline.json").read_bytes())
            self.s3.put_object("", f"{work}/timeline.json", tl.model_copy(
                update={"title": event["title"]}).model_dump_json().encode())
            workflow.publish(event, self.table, _files(self.s3, work))
        except Exception as exc:
            log.warning("processing stopped: %s", exc)
            reason = str(exc) if isinstance(exc, Rejected) else type(exc).__name__
            cause = json.dumps({"errorMessage": reason})
            workflow.mark_failed({**event, "error": {"Error": "Rejected", "Cause": cause}}, self.table)


def _files(s3: Folder, work: str):
    return SimpleNamespace(read=lambda name: s3.get_object("", f"{work}/{name}")["Body"].read())


def _digest(path: Path) -> str:
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


class Local:
    def __init__(self, home: Path = HOME, port: int = PORT):
        import boto3
        from moto import mock_aws

        self.home, self.lock = home, threading.RLock()
        for key in ("AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY", "AWS_SESSION_TOKEN"):
            os.environ[key] = "local"  # real credentials can never be used from here
        self.aws = mock_aws()
        self.aws.start()
        self.s3 = Folder(home / "media", f"http://{HOST}:{port}")
        self.table = boto3.resource("dynamodb", region_name="ap-south-1").create_table(
            TableName="local", BillingMode="PAY_PER_REQUEST",
            KeySchema=[{"AttributeName": "PK", "KeyType": "HASH"}, {"AttributeName": "SK", "KeyType": "RANGE"}],
            AttributeDefinitions=[{"AttributeName": k, "AttributeType": "S"} for k in ("PK", "SK")])
        self.client = self.table.meta.client
        self.store, self.machine = RecipeStore(self.table), Machine(self.table, self.s3)
        self.saved = home / "table.json"
        api.question_models = models_off
        if self.saved.exists():
            for row in json.loads(self.saved.read_text(encoding="utf-8")):
                self.table.put_item(Item=self._plain(row))
        self._seed()

    @staticmethod
    def _plain(row):
        from decimal import Decimal
        return json.loads(json.dumps(row), parse_float=Decimal)

    def keep(self) -> None:
        rows = self.table.scan()["Items"]
        text = json.dumps(rows, ensure_ascii=False, default=lambda d: int(d) if d == int(d) else float(d))
        with self.lock:
            self.home.mkdir(parents=True, exist_ok=True)
            new = self.saved.with_suffix(".new")
            new.write_text(text, encoding="utf-8")
            new.replace(self.saved)

    def _seed(self) -> None:
        """Opens with a practice recipe, and the real clip if it is on this computer."""
        if self._outdated("practice", sample.timeline().model_dump_json().encode()):
            work = self.s3.path(f"work/{USER}/practice")
            if not (work / "proxy.mp4").exists():
                work.mkdir(parents=True, exist_ok=True)
                source = self.home / "practice.mp4"
                subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-y", "-f", "lavfi", "-i",
                                f"testsrc2=d={sample.SECONDS}:s=640x360:r=10", "-f", "lavfi", "-i",
                                f"sine=f=220:d={sample.SECONDS}", "-shortest", str(source)], check=True)
                prepare(source, work)
            self._ready("practice", sample.timeline())
        clip = self.home / "clip"
        if (clip / "timeline.json").exists() and self._outdated("clip", (clip / "timeline.json").read_bytes()):
            work = self.s3.path(f"work/{USER}/clip")
            if not (work / "proxy.mp4").exists():
                prepare(clip / "source", work)
            self._ready("clip", Timeline.model_validate_json((clip / "timeline.json").read_bytes()))
        self.keep()

    def _outdated(self, recipe_id: str, made: bytes) -> bool:
        """Missing, or made by an older engine. Then it starts afresh, without its edits."""
        file = self.s3.path(f"work/{USER}/{recipe_id}/timeline.json")
        if self.store.get(USER, recipe_id) and file.exists() and (
                Timeline.model_validate_json(file.read_bytes()) == Timeline.model_validate_json(made)):
            return False
        self.table.delete_item(Key={"PK": f"USER#{USER}", "SK": f"RECIPE#{recipe_id}"})
        return True

    def _ready(self, recipe_id: str, tl: Timeline) -> None:
        self.s3.put_object("", f"work/{USER}/{recipe_id}/timeline.json", tl.model_dump_json().encode())
        self.store.create(USER, recipe_id, tl.title, ["hi-IN", "en-IN"])
        self.table.update_item(
            Key={"PK": f"USER#{USER}", "SK": f"RECIPE#{recipe_id}"}, UpdateExpression="SET #s = :ready, recipe = :r",
            ExpressionAttributeNames={"#s": "status"},
            ExpressionAttributeValues={":ready": "READY", ":r": TimelineView(tl).recipe().model_dump_json()})

    def api(self, method: str, path: str, body: str | None) -> dict:
        for m, pattern, route in ROUTES:
            found = pattern.match(path)
            if m == method and found:
                value = unquote(found.group(1)) if found.groups() else None
                event = {"routeKey": route, "body": body, "pathParameters": {"id": value, "name": value},
                         "requestContext": {"authorizer": {"jwt": {"claims": {"sub": USER}}}}}
                if route.endswith("/coach"):
                    return {"statusCode": 503, "body": json.dumps({"message": "Photo comparison uses a paid model, so "
                                                                              "it is off on this computer."})}
                result = dispatch(event, self.store, self.s3, "local", self.machine, "local")
                if method != "GET":
                    self.keep()
                return result
        return {"statusCode": 404, "body": json.dumps({"message": "Route not found."})}


def handler(app: Local, web_origin: str):
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *args):
            pass

        def _headers(self, status: int, length: int, kind: str = "application/json", **extra):
            self.send_response(status)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(length))
            self.send_header("Access-Control-Allow-Origin", web_origin)
            self.send_header("Access-Control-Allow-Headers", "authorization, content-type")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, PUT, DELETE")
            for name, value in extra.items():
                self.send_header(name.replace("_", "-"), value)
            self.end_headers()

        def do_OPTIONS(self):
            self._headers(204, 0)

        def _serve(self):
            path = urlsplit(self.path).path
            if self.headers.get("Origin") not in (None, web_origin):  # no other site may use this server
                return self._headers(403, 0)
            length = int(self.headers.get("Content-Length") or 0)
            if path.startswith("/media/") and self.command == "GET":
                return self._media(unquote(path[7:]))
            if path.startswith("/upload/") and self.command == "POST":
                return self._upload(unquote(path[8:]), length)
            text = self.rfile.read(length).decode() if length else None
            result = app.api(self.command, path, text)
            data = (result.get("body") or "").encode()
            self._headers(result["statusCode"], len(data))
            self.wfile.write(data)

        do_GET = do_POST = do_PUT = do_DELETE = _serve

        def _media(self, key: str):
            """Ranges matter: without them a browser cannot jump inside a video."""
            try:
                file = app.s3._need(key)
            except (ClientError, ValueError):
                return self._headers(404, 0)
            size = file.stat().st_size
            kind = {".mp4": "video/mp4", ".jpg": "image/jpeg"}.get(file.suffix, "application/octet-stream")
            m = re.fullmatch(r"bytes=(\d+)-(\d*)", self.headers.get("Range") or "")
            first, last = (int(m[1]), min(int(m[2] or size - 1), size - 1)) if m else (0, size - 1)
            if first > last:
                return self._headers(416, 0, Content_Range=f"bytes */{size}")
            extra = {"Accept_Ranges": "bytes"} | ({"Content_Range": f"bytes {first}-{last}/{size}"} if m else {})
            self._headers(206 if m else 200, last - first + 1, kind, **extra)
            with file.open("rb") as f:
                f.seek(first)
                left = last - first + 1
                try:
                    while left > 0 and (block := f.read(min(left, 1 << 18))):
                        self.wfile.write(block)
                        left -= len(block)
                except (BrokenPipeError, ConnectionError):  # the browser jumped somewhere else
                    self.close_connection = True

        def _upload(self, key: str, length: int):
            if not re.fullmatch(rf"raw/{USER}/[\w-]+/source", key) or not 0 < length <= 1_074_000_000:
                return self._headers(403, 0)
            target = app.s3.path(key)
            target.parent.mkdir(parents=True, exist_ok=True)
            raw = target.with_suffix(".form")
            with raw.open("wb") as f:
                left = length
                while left > 0 and (block := self.rfile.read(min(left, 1 << 20))):
                    f.write(block)
                    left -= len(block)
            head = f"Content-Type: {self.headers['Content-Type']}\r\n\r\n".encode()
            form = BytesParser(policy=HTTP).parsebytes(head + raw.read_bytes())
            part = next(p for p in form.iter_parts() if p.get_param("name", header="content-disposition") == "file")
            target.write_bytes(part.get_payload(decode=True))
            raw.unlink()
            self._headers(204, 0)

    return Handler


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    if not shutil.which("ffmpeg"):
        raise SystemExit("ffmpeg is needed. Install it and make sure it is on your PATH.")
    origin = f"http://{HOST}:{WEB_PORT}"
    server = ThreadingHTTPServer((HOST, PORT), handler(Local(), origin))
    web = Path(__file__).parents[3] / "web"
    env = {**os.environ, "VITE_USE_FIXTURE": "false", "VITE_LOCAL_API": f"http://{HOST}:{PORT}"}
    vite = subprocess.Popen([shutil.which("npm"), "run", "dev", "--", "--host", HOST, "--port", str(WEB_PORT),
                             "--strictPort", "--bypass-lock"], cwd=web, env=env)
    print(f"\nAndaaz Se is running at {origin}/recipes  (no AWS, no cost). Press Ctrl+C to stop.\n", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        vite.terminate()


if __name__ == "__main__":
    main()
