"""Amazon Bedrock AgentCore entry point: every engine stage in one process. Needs Prepare and Transcribe first."""
import os

from bedrock_agentcore.runtime import BedrockAgentCoreApp

from .engine import stages
from .engine.view import TimelineView

app = BedrockAgentCoreApp()


def run(payload: dict, s3, **options) -> dict:
    files = stages.Files(s3, os.environ["MEDIA_BUCKET"], payload)
    return TimelineView(stages.run_all(stages.Run(files, payload, **options))).recipe().model_dump(mode="json")


@app.entrypoint
def invoke(payload):
    import boto3

    return run(payload, boto3.client("s3"))


if __name__ == "__main__":
    app.run()
