"""Checks the Strands calls the agents depend on. Run with: pytest -m aws"""
import os

import pytest
from pydantic import BaseModel
from strands import Agent
from strands.models import BedrockModel

MODEL = os.environ.get("FAST_MODEL", "in.anthropic.claude-haiku-4-5-20251001-v1:0")


class Reply(BaseModel):
    word: str


@pytest.mark.aws
def test_strands_structured_output():
    agent = Agent(model=BedrockModel(model_id=MODEL, region_name="ap-south-1"), callback_handler=None)
    result = agent("Reply with the word halwa", structured_output_model=Reply)
    assert result.structured_output.word.lower() == "halwa"
