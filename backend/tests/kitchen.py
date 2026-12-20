"""A pretend S3 and pretend models, so whole runs can be tested for free."""
import json
import threading
from io import BytesIO

from botocore.exceptions import ClientError
from PIL import Image

from andaaz.engine.contracts import RawAmount, RawLines, RawPours, RawReading, RawRecipe, RawTiles
from andaaz.engine.llm import Budget

SUB, RID = "u-1", "r-1"


def jpeg(shade=120):
    out = BytesIO()
    Image.new("RGB", (64, 36), (shade, shade, shade)).save(out, "JPEG")
    return out.getvalue()


class MemoryS3:
    def __init__(self, files=None):
        self.files = dict(files or {})

    def get_object(self, Bucket, Key):
        if Key not in self.files:
            raise ClientError({"Error": {"Code": "NoSuchKey", "Message": Key}}, "GetObject")
        return {"Body": BytesIO(self.files[Key])}

    def put_object(self, Bucket, Key, Body):
        self.files[Key] = Body


class FakeModels:
    """Answers by schema. A handler gets the prompt and tools, and may raise."""

    def __init__(self, reading=None, pours=None, tiles=None, amount=None, recipe=None, hers=None):
        self.handlers = {RawReading: reading, RawPours: pours, RawTiles: tiles, RawAmount: amount, RawRecipe: recipe,
                         RawLines: hers}
        self.asked, self.calls, self.lock, self.budget = [], [], threading.Lock(), None

    def __call__(self, cap, seconds_left):  # a stage asks for its own gateway
        self.budget, self.calls = Budget(cap), []
        return self

    def ask(self, role, system, prompt, schema, *, tools=(), max_tokens=0, about=None, reads=0):
        with self.lock:
            self.asked.append(schema.__name__)
        handler = self.handlers[schema]
        if handler is None:
            raise RuntimeError("model down")
        answer = handler(prompt, {t.tool_name: t for t in tools})
        answer = schema.model_validate(answer)
        with self.lock:  # what the real gateway keeps
            self.calls.append({**about, "role": role, "at": len(self.calls), "seconds": 1, "cost": 0.001, "tokens": [1000, 100],
                               "tools": [], "answer": answer.model_dump(mode="json", exclude_none=True)})
        return answer

    def embed(self, *, image=None, text=None):
        return [1.0, 0.0, 0.5]


def transcript(*words):
    """(text, start) pairs, half a second each."""
    return json.dumps({"results": {"items": [
        {"type": "pronunciation", "start_time": str(t), "end_time": str(t + 0.5),
         "alternatives": [{"content": w, "confidence": "0.9"}]} for w, t in words]}}).encode()


def kitchen(words=(), seconds=20, shade=120, audio=True):
    """One prepared recording: the event the workflow passes around, and its files."""
    frames = int(seconds * 2)
    event = {"sub": SUB, "recipeId": RID, "title": "Halwa", "languages": ["hi-IN", "en-IN"], "execution": f"{RID}-abc",
             "prepared": {"duration": seconds, "frames": frames, "hasAudio": audio, "source": "etag-2"}}
    flat = [0.1] * frames
    files = {f"work/{SUB}/{RID}/frames/{n * 500:09d}.jpg": jpeg(shade) for n in range(frames)}
    files[f"work/{SUB}/{RID}/signals.json"] = json.dumps({
        "loud": [0.1] * int(seconds * 10), "hiss": [0.1] * int(seconds * 10), "motion": flat, "lasting": flat,
        "bright": [shade] * frames}).encode()
    s3 = MemoryS3(files)
    from andaaz.engine.stages import Files

    if words:
        run = Files(s3, "b", event).run
        s3.files[f"work/{SUB}/{RID}/{run}/transcript.json"] = transcript(*words)
    return event, s3
