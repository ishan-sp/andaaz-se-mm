"""Amazon Bedrock AgentCore entry point: the same understand step, hosted as an agent runtime."""
import os

from bedrock_agentcore.runtime import BedrockAgentCoreApp

from .workflow import understand

app = BedrockAgentCoreApp()


def run(payload: dict, s3) -> dict:
    return understand(payload, s3, os.environ["MEDIA_BUCKET"])


@app.entrypoint
def invoke(payload):
    import boto3

    return run(payload, boto3.client("s3"))


if __name__ == "__main__":
    app.run()
