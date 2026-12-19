"""Build the web app and publish its static files to the existing Amplify branch."""

import argparse
import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path
from urllib.request import Request, urlopen
from zipfile import ZIP_DEFLATED, ZipFile

import boto3

WEB = Path(__file__).resolve().parents[1] / "web"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--demo", type=Path, help="An approved MP4 to publish at /demo/andaaz-se.mp4")
    args = parser.parse_args()
    if args.demo and (args.demo.suffix.lower() != ".mp4" or not args.demo.is_file()):
        parser.error("--demo must be an existing MP4")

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
    npm = shutil.which("npm") or parser.error("Install Node.js first")  # npm.cmd on Windows
    subprocess.run([npm, "run", "build"], cwd=WEB, env=env, check=True)

    client = session.client("amplify")
    with tempfile.TemporaryDirectory() as folder:
        bundle = Path(folder) / "site.zip"
        dist = WEB / "dist"
        with ZipFile(bundle, "w", ZIP_DEFLATED) as archive:
            for file in sorted(dist.rglob("*")):
                if file.is_file():
                    archive.write(file, file.relative_to(dist))
            if args.demo:
                archive.write(args.demo, "demo/andaaz-se.mp4")
        deployment = client.create_deployment(appId=app, branchName="main")
        request = Request(deployment["zipUploadUrl"], data=bundle.read_bytes(), method="PUT")
        with urlopen(request, timeout=60):
            pass
    job = client.start_deployment(appId=app, branchName="main", jobId=deployment["jobId"])
    print(json.dumps({"origin": outputs["WebOrigin"], "jobId": job["jobSummary"]["jobId"]}))


if __name__ == "__main__":
    main()
