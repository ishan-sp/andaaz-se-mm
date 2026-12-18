# Andaaz Se

Film an elder cooking and get a recipe a first-timer can follow, where every line traces back to the moment they said or showed it.

Built for AWS Winter Hacks (17-20 December 2026). **Work in progress.**

- [Live app](https://main.d3aeha51twbtys.amplifyapp.com)
- [Demo video (1:58)](https://main.d3aeha51twbtys.amplifyapp.com/demo/andaaz-se.mp4)
- [Design](docs/superpowers/specs/2026-12-17-andaaz-se-design.md)
- [Implementation plan](docs/superpowers/plans/2026-12-17-andaaz-se.md)
- [Hackathon handoff](docs/hackathon-handoff.md)

## How it works

```mermaid
flowchart LR
    Browser -->|Cognito JWT| API[API Gateway + Lambda]
    Browser -->|Presigned upload| S3[(Private S3)]
    API --> DynamoDB[(DynamoDB)]
    API --> Workflow[Step Functions]
    Workflow --> FFmpeg[Prepare on Lambda]
    FFmpeg --> Transcribe[Amazon Transcribe]
    Transcribe --> Strands[Strands Agents on Lambda]
    Strands --> Bedrock[Amazon Bedrock]
    Strands --> Publish[Publish on Lambda]
    Publish --> DynamoDB
```

Transcribe timestamps the commentary. Strands finds cues by word index and
compares nearby frames. The browser shows four evidence labels: Heard, Seen,
Confirmed and Unknown. Ask Dadi lets a person fill in an amount that the recording
does not establish. Cook mode includes a timer and a photo comparison; the
comparison describes visual similarity and does not assess food safety.

## Measured smoke run

On a 28-second [gajar ka halwa excerpt by Farheen cooking 4u][smoke-video]
(YouTube Creative Commons Attribution; trimmed from 0:58–1:26), the deployed
workflow completed in **59.35 seconds** and published four steps and one Ask
Dadi question. Both ingredient quantities were marked Unknown (**2/2**).
A separate CueSpotter replay matched **4/5** manually labeled word spans
(**80% recall**). Neither of the two annotated numeric references had a
comparable structured range, so range coverage is **not measured**.
These results are from one excerpt, not a multilingual accuracy benchmark.
Run `python evals/run.py` to reproduce the score from the saved annotations.

[smoke-video]: https://www.youtube.com/watch?v=_HfYwMJ8RAw

## Privacy and limits

Recipe routes require a Cognito token. DynamoDB keys are scoped to the signed-in
user and media is private, with short-lived signed links and 30-day object
expiration. The upload form asks for consent; the configured Bedrock inference
profile may process frames outside India. Deleting a recipe also removes its
stored video and derived files. The project does not bundle cooking footage.

Off-camera gestures and ambiguous narration can leave quantities Unknown.
The Heard label checks that a spoken quantity cue exists; it does not establish
numeric equality across languages. Test recipes against the source clip.

## Backend

Python 3.12. From the repository root (Git Bash on Windows):

```bash
python -m venv backend/.venv
backend/.venv/Scripts/python -m pip install -e "backend[dev]"
cd backend
.venv/Scripts/python -m pytest          # offline tests
.venv/Scripts/python -m pytest -m aws   # calls Bedrock, costs money
```

`FAST_MODEL` overrides the model used by the AWS test (default `in.anthropic.claude-haiku-4-5-20251001-v1:0`).

## Web

```sh
cd web
npm ci
npm run dev
```

The default mode uses a sample recipe and does not upload files. For the live
stack, use the `ApiUrl`, `UserPoolId`, and `UserPoolClientId` CDK outputs:

```sh
VITE_USE_FIXTURE=false \
VITE_API_URL=<api-url> \
VITE_USER_POOL_ID=<user-pool-id> \
VITE_USER_POOL_CLIENT_ID=<public-client-id> \
npm run dev -- --host localhost --port 5173 --strictPort
```

Use that localhost configuration only with a stack that explicitly allows
`http://localhost:5173`. The current deployment allows the hosted origin only;
use the [live app](https://main.d3aeha51twbtys.amplifyapp.com) for AWS-backed
uploads. Sign in or create a Cognito account and verify your email. The API reports
the current processing stage; the browser checks it every three seconds.

Run `npx playwright install chromium`, then `npm test` for the offline web
suite. `npm run build` type-checks and builds the web app.

## Infrastructure

Needs Docker running and the backend virtual environment on your `PATH`.

```bash
backend/.venv/Scripts/python -m pip install -r infra/requirements.txt
source backend/.venv/Scripts/activate
cd infra && pytest && npx aws-cdk@2 deploy andaaz -c hosting=true
```

For hosting, keep the CDK context flag `-c hosting=true` on updates. It makes
the Amplify origin the browser origin allowed by S3 and API Gateway. After
the stack update and `npm ci` in `web`, run `python publish_web.py` from `infra`
to build and publish the static site. Pass `--demo /path/to/demo.mp4` to include
the submission video in a new static deployment.

## AI tools used

Claude Code and OpenCode, with third-party agent skills, and AWS MCP for AWS
inspection. See [web credits](web/CREDITS.md) for the font and 3D scene.
