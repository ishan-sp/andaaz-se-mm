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
    Workflow --> Prepare[Prepare: ffmpeg on Lambda]
    Prepare --> Listen[Listen: Transcribe + Claude Haiku]
    Prepare --> Watch[Watch: Claude Haiku + Titan embeddings]
    Listen --> Resolve[Resolve: Strands agent on Claude Sonnet]
    Watch --> Resolve
    Resolve --> Measure[Measure: Strands agent]
    Measure --> Compose[Compose, then audit in code]
    Compose --> Publish[Publish]
    Publish --> DynamoDB
```

**The video says what happened. Speech explains it. Models propose, and code decides.**

- The whole video is watched without the words, and the speech is read without the video. Code then matches what
  she said to what went in.
- An agent looks again at anything unclear: said but not seen, seen but not said, or two possible moments.
- Vague amounts are estimated as a range against something visible, such as a spoon or the pan. Otherwise they stay
  Unknown and become an Ask Dadi question.
- The writer model places slots, and code fills in amounts and times. A step with a number of its own is refused.
- Every stage has a cost cap (together $2.50 per video) and saves its result, so a retry does not pay twice. If the
  speech or the video cannot be read, the other half still gives a recipe.

The browser shows four evidence labels: Heard, Seen, Confirmed and Unknown. Cook mode includes a timer and a photo
comparison, which describes visual similarity and does not assess food safety.

## Measured smoke run

One run of the deployed workflow on a 28-second [gajar ka halwa excerpt by Farheen cooking 4u][smoke-video]
(YouTube Creative Commons Attribution; trimmed from 0:58–1:26), against labels made by hand before the engine ran:

| | Result |
|---|---|
| Time, start to finish | **68 seconds** |
| Model cost | **$0.16** |
| Ingredient additions found and named | **2/2** |
| Ingredients that were not there | **1** (an emptied white bowl was read as milk) |
| Spoken times read exactly | **2/2** |
| Amounts estimated from the video | carrot 3–4 cups; ghee left Unknown |

The false milk led to a stricter rule: an addition nobody mentions is now left out, and asked about, unless two models
name it independently. That rule is covered by tests and has not yet been measured on a real run. Amount estimates
have not been checked against weighed ingredients. This is one excerpt, not an accuracy benchmark. Run
`python evals/run.py` to reproduce the score from the saved timeline.

[smoke-video]: https://www.youtube.com/watch?v=_HfYwMJ8RAw

## Privacy and limits

Recipe routes require a Cognito token. DynamoDB keys are scoped to the signed-in
user and media is private, with short-lived signed links and 30-day object
expiration. The upload form asks for consent; the configured Bedrock inference
profile may process frames outside India. Deleting a recipe also removes its
stored video and derived files. The project does not bundle cooking footage.

Off-camera gestures and ambiguous narration can leave quantities Unknown.
The Heard label means code read the number from her words. It understands digits and
Hindi and English number words; amounts in other languages are offered as a question. Test recipes against the source clip.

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
