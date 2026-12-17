import os

import pytest
from pydantic import BaseModel
from strands import Agent
from strands.models import BedrockModel


class Reply(BaseModel):
    word: str


@pytest.mark.skipif(
    os.environ.get("ANDAAZ_RUN_AWS_TESTS") != "1",
    reason="set ANDAAZ_RUN_AWS_TESTS=1 to call Bedrock",
)
def test_strands_structured_output():
    model = BedrockModel(
        model_id=os.environ.get("FAST_MODEL", "in.anthropic.claude-haiku-5-5"),
        region_name="ap-south-1",
    )
    agent = Agent(model=model, callback_handler=None)
    result = agent("Reply with the word halwa", structured_output_model=Reply)
    assert result.structured_output.word.lower() == "halwa"
