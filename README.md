# Andaaz Se

Film an elder cooking and get a recipe a first-timer can follow, where every line traces back to the moment they said or showed it.

Built for AWS Winter Hacks (17-20 December 2026).

- [Live app](https://main.d3aeha51twbtys.amplifyapp.com) and [two example recipes](https://main.d3aeha51twbtys.amplifyapp.com/examples), no sign-in needed
- [Demo video (1:58)](https://main.d3aeha51twbtys.amplifyapp.com/demo/andaaz-se.mp4)
- [How the engine works](docs/architecture/FINAL_ARCHITECTURE.md), [how well](docs/architecture/EVALUATION_REPORT.md) and [what it costs](docs/architecture/COST_ANALYSIS.md)
- [Design](docs/superpowers/specs/2026-12-17-andaaz-se-design.md) and [interface](docs/superpowers/specs/2026-12-19-interface-design.md)
- [Implementation plan](docs/superpowers/plans/2026-12-17-andaaz-se.md)
- [Audit](ANDaz_SE_AUDIT.md) and [improvements, with before and after](ANDAZ_SE_IMPROVEMENTS.md)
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

- One model watches the whole video without her words or the dish's name, so it can't see what it expects. Another reads
  her words, the pictures and those moments together. Code then checks that they agree.
- A food with no moment of its own, or two foods on one moment, gets a closer look at that stretch, up to three times.
- Vague amounts are estimated as a range against something visible, such as a spoon or the pan. Otherwise they stay
  Unknown and become an Ask Dadi question. So does a number the recording garbles, or one that can't be right, such as a cup of salt.
- The writer model places slots, and code fills in amounts and times. A step with a number of its own is refused.
- Every stage has a cost cap (together $3.16 of model calls per video, and $3.28 with Transcribe at the 20-minute limit) and saves its result, so a retry does not pay twice. If the
  speech or the video cannot be read, the other half still gives a recipe.

`engine/story.py` turns the result into one document for every screen: ingredients with totals, steps, the moments each
thing went in, why we believe each amount, open questions and a short film made of cuts over the original. A person can
jump to any moment, answer or correct anything, undo it, and go back to the original. Corrections are kept as a log on
top of the engine's timeline, which never changes. When she gives two different amounts, the app asks which is right.

One page holds everything: what you need, what was estimated or is missing, and her own tips, each playable. Cooking goes step
by step beside her video. It says so when the video stops before the dish is done, and lists ingredients that were
laid out but never seen going in. General kitchen help is always labelled as not hers, and never enters a step.

One box finds, answers and fixes: "when does the milk go in?", "can I use butter?", "ghee was 3 tbsp". Code handles the
common cases for free; a small model reads the rest. When the answer is in the picture, such as "what colour should it be?", it
looks at nine frames of her video and plays the moment. It can only suggest edits the app already has, and nothing changes
until a person accepts it.

**Ask Dadi.** The open questions are also written in the language she spoke, in one message to send her.

**How it was made.** Every recipe has a second side. It shows what the engine did to that video, on the video's own frames:
her words and what each was read as, the contact sheets the model saw, the frames placed by their Titan embeddings, the
score of every pairing of words and moments, the tools the agent chose and what they returned, each refused estimate and
why, the drafts the checker sent back, the cuts, and every call with its time and cost. The engine records this as it
works (`engine/making.py`). The gongura pulihora example shows a real run. The
gajar ka halwa video is an illustration, so its model answers are written by hand, and the page says so.

She also puts herself right: "milk... no, I added curd" becomes one ingredient, at the moment it went in, with a note.

The start page and two example recipes are open to everyone. They can be changed freely, and changes stay in the browser
tab. Gongura pulihora was made by the deployed workflow from a [real video by Annapurna's Food Stories][gongura-video]
(YouTube Creative Commons Attribution). Gajar ka halwa is an illustration [rendered in Blender](web/art/README.md), with a
computer-made voice. On the recipe page the text follows
the video, pointing at an ingredient shows its moments on the timeline, and dragging corrects them.

The browser shows where each amount comes from: From her, From the video, Confirmed, or Ask her. Cook mode includes a timer and a photo
comparison. It places your pan along hers, says how it differs and shows the moment it is most like. It does not assess food safety.

## Measured offline

`python evals/bench.py` is free and runs in seconds. It reads spoken amounts in ten languages and plays 15 scripted kitchens
through the real code, with scripted model answers. So it measures our code, not the models.

| | Before 20 December | Now |
|---|---|---|
| 72 phrases written by a model that never saw our word lists | 8 right, 4 misread | 72 right (67 at first sight) |
| Amounts right in the kitchens | 8 of 17 (14 kitchens) | 17 of 19 (15 kitchens) |
| Wrong amounts shown as certain | 4 | 0 (the other 2 become questions) |

## Measured on a full video

Three full runs on Bedrock of a 3 min 48 s Cucumber poha video in Hindi, against notes written by hand:

| | Run 1 | Run 2 | Run 3 |
|---|---|---|---|
| Foods found, with none invented | 100% | 100% | 100% |
| Amounts she said, right | 100% | 100% | 100% |
| Foods placed at a real pour | 77.8% | 75% | 100% |
| Checks passed, of 18 | 12 | 14 | 17 |
| Cost | $0.52 | $0.51 | $0.45 |

What she makes and how much is steady. The exact second of a pour is not. The engine was built while looking at this video, so it
is not a blind test. Failures and a Kannada video are in the [evaluation report](docs/architecture/EVALUATION_REPORT.md).

## First smoke run, on an earlier engine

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

A later run of engine 2.1 on this computer, on the same excerpt ($0.16, 43 seconds), found 2/2 additions and nothing that
was not there. Its estimates were ghee 1–2 tbsp and carrot 0.75–1.25 kg. The carrot range moved a lot between runs, so
treat estimates as rough.

The false milk led to a stricter rule: an addition nobody mentions is now left out, and asked about, unless two models
name it independently. That rule is covered by tests and has not yet been measured on a real run. Amount estimates
have not been checked against weighed ingredients. This is one excerpt, not an accuracy benchmark. Run
`python evals/run.py` to reproduce the score from the saved timeline.

[smoke-video]: https://www.youtube.com/watch?v=_HfYwMJ8RAw
[gongura-video]: https://www.youtube.com/watch?v=siIUIM5bpuQ

## Privacy and limits

Recipe routes require a Cognito token. The public examples never reach the API. DynamoDB keys are scoped to the signed-in
user and media is private, with short-lived signed links and 30-day object
expiration. The upload form asks for consent; the configured Bedrock inference
profile may process frames outside India. Deleting a recipe also removes its
stored video and derived files. The repository holds no cooking video, only
small frames and the transcript from the openly licensed gongura example.

Off-camera gestures and ambiguous narration can leave quantities Unknown.
The From her label means code read the number from her words. It understands digits and
number words in the ten languages offered. Test recipes against the source clip.

## Try it on your computer

No AWS account and no cost. You need Python 3.12, Node, ffmpeg, and both sets of packages installed.

```bash
cd backend
python -m andaaz.local     # then open http://127.0.0.1:5180/recipes
```

It runs the real API over a local database and folder, with a practice recipe that contains every kind of doubt we
handle. Its video is a test pattern with a clock, not a kitchen. Uploads are prepared for real, then stop, because the
paid models are off. Data stays in `backend/.local/`, which Git ignores.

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

This opens a preview with the two example recipes. The gongura video file is not in Git, so that one plays only on the
live app. **It cannot sign in or upload.** To use your
own video, open the [live app](https://main.d3aeha51twbtys.amplifyapp.com). For the live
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
to build and publish the static site. Put the gongura video at `web/public/sample/gongura/gongura.mp4` first, or that
example goes live without its video. Pass `--demo /path/to/demo.mp4` to include
the submission video in a new static deployment.

## AI tools used

Claude Code and OpenCode, with third-party agent skills, and AWS MCP for AWS
inspection. See [web credits](web/CREDITS.md) for the font, 3D scene, example video and voice.
