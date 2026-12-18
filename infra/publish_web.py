"""Build the web app and publish its static files to the existing Amplify branch."""

import json
import os
import subprocess
import tempfile
from pathlib import Path
from urllib.request import Request, urlopen
from zipfile import ZIP_DEFLATED, ZipFile

import boto3

WEB = Path(__file__).resolve().parents[1] / "web"


def main():
    session = boto3.Session(region_name="ap-south-1")
    stack = session.client("cloudformation").describe_stacks(StackName="andaaz")["Stacks"][0]
    outputs = {entry["OutputKey"]: entry["OutputValue"] for entry in stack["Outputs"]}
    env = {
        **os.environ,
        "VITE_USE_FIXTURE": "false",
        "VITE_API_URL": outputs["ApiUrl"],
        "VITE_USER_POOL_ID": outputs["UserPoolId"],
        "VITE_USER_POOL_CLIENT_ID": outputs["UserPoolClientId"],
    }
    app = outputs["HostingAppId"]
    subprocess.run(["npm", "run", "build"], cwd=WEB, env=env, check=True)

    client = session.client("amplify")
    with tempfile.TemporaryDirectory() as folder:
        bundle = Path(folder) / "site.zip"
        dist = WEB / "dist"
        with ZipFile(bundle, "w", ZIP_DEFLATED) as archive:
            for file in sorted(dist.rglob("*")):
                if file.is_file():
                    archive.write(file, file.relative_to(dist))
        deployment = client.create_deployment(appId=app, branchName="main")
        request = Request(deployment["zipUploadUrl"], data=bundle.read_bytes(), method="PUT")
        with urlopen(request, timeout=60):
            pass
    job = client.start_deployment(appId=app, branchName="main", jobId=deployment["jobId"])
    print(json.dumps({"origin": outputs["WebOrigin"], "jobId": job["jobSummary"]["jobId"]}))


if __name__ == "__main__":
    main()
