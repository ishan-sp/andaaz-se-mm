"""The only door to the models. Counts money and time, so a run cannot overspend or overrun."""
import base64
import json
import threading
import time
from collections.abc import Callable

from ..agents.models import fast, vision

# US dollars per million tokens (input, output). Haiku includes the regional premium.
PRICES = {"fast": (1.10, 5.50), "vision": (3.00, 15.00)}
EMBED_PRICE = 0.00006  # per image; text costs less, so this rounds up
EMBED_MODEL = "amazon.titan-embed-image-v1"
EMBED_SIZE = 384


class OutOfBudget(Exception):
    """The stage reached its spending cap."""


class OutOfTime(Exception):
    """The stage must stop now to save what it has."""


class Budget:
    def __init__(self, cap: float):
        self.cap, self.spent, self._held, self._lock = cap, 0.0, 0.0, threading.Lock()

    def hold(self, amount: float) -> None:
        with self._lock:
            if self.spent + self._held + amount > self.cap:
                raise OutOfBudget
            self._held += amount

    def settle(self, held: float, cost: float) -> None:
        with self._lock:
            self._held -= held
            self.spent += cost


class Models:
    def __init__(self, cap: float, seconds_left: Callable[[], float] = lambda: 1e9):
        self.budget, self.seconds_left, self._bedrock = Budget(cap), seconds_left, None

    def ask(self, role: str, system: str, prompt, schema, *, tools=(), max_tokens: int = 1500):
        """One structured answer. Raises OutOfBudget or OutOfTime before starting, never halfway."""
        from strands import Agent

        if self.seconds_left() < 60:
            raise OutOfTime
        price_in, price_out = PRICES[role]
        held = (6000 * price_in + max_tokens * price_out) / 1e6 * (2 if tools else 1)
        self.budget.hold(held)
        agent = Agent(model=(fast if role == "fast" else vision)(max_tokens=max_tokens), system_prompt=system,
                      tools=list(tools), callback_handler=None)
        try:
            answer = agent(prompt, structured_output_model=schema).structured_output
            if answer is None:
                raise ValueError("the model gave no structured answer")
            return answer
        finally:  # a failed call still costs money
            used = agent.event_loop_metrics.accumulated_usage
            self.budget.settle(held, (used["inputTokens"] * price_in + used["outputTokens"] * price_out) / 1e6)

    def embed(self, *, image: bytes | None = None, text: str | None = None) -> list[float]:
        if self.seconds_left() < 60:
            raise OutOfTime
        if self._bedrock is None:
            import boto3
            from botocore.config import Config

            self._bedrock = boto3.client("bedrock-runtime", region_name="ap-south-1", config=Config(
                max_pool_connections=16, retries={"max_attempts": 8, "mode": "adaptive"}))
        self.budget.hold(EMBED_PRICE)
        body = {"embeddingConfig": {"outputEmbeddingLength": EMBED_SIZE}}
        if image is not None:
            body["inputImage"] = base64.b64encode(image).decode()
        if text is not None:
            body["inputText"] = text[:400]
        try:
            reply = self._bedrock.invoke_model(modelId=EMBED_MODEL, body=json.dumps(body))
            return json.loads(reply["body"].read())["embedding"]
        finally:
            self.budget.settle(EMBED_PRICE, EMBED_PRICE)


def clock(limit_ms: Callable[[], int] | None = None) -> Callable[[], float]:
    """Seconds left, from the Lambda context or a 14 minute default."""
    if limit_ms:
        return lambda: limit_ms() / 1000
    end = time.monotonic() + 840
    return lambda: end - time.monotonic()
