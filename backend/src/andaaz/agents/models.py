"""Model choice and output caps. The caps bound what one call can cost."""
import os

from strands.models import BedrockModel

FAST_DEFAULT = "in.anthropic.claude-haiku-4-5-20251001-v1:0"
VISION_DEFAULT = "global.anthropic.claude-sonnet-4-6"


def _model(env: str, default: str, max_tokens: int) -> BedrockModel:
    return BedrockModel(model_id=os.environ.get(env, default), region_name="ap-south-1", max_tokens=max_tokens)


def fast() -> BedrockModel:
    return _model("FAST_MODEL", FAST_DEFAULT, 8000)


def vision(max_tokens: int = 1500) -> BedrockModel:
    return _model("VISION_MODEL", VISION_DEFAULT, max_tokens)
