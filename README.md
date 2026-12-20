# Andaaz Se

Andaaz Se helps first-time cooks recreate family recipes from the way their elders actually cook. When Dadi makes gajar ka halwa, she might say *thoda sa* while pouring ghee or show what the carrots should look like before adding the next ingredient. A transcript captures her words, but it misses what she showed with her hands and what changed in the pan.

Upload a cooking video and Andaaz Se turns it into an ingredient list, step-by-step instructions, and playable clips from the original recording. It distinguishes amounts the cook said, amounts estimated from the footage, and amounts confirmed by a person. If the recording doesn’t establish an amount, Ask Dadi turns it into a question you can send to the cook in the language she spoke. You can review the evidence, correct a result, and undo a change. Cook Along plays one step at a time, with the cook’s tips and timers alongside it.

Built for AWS Winter Hacks (17-20 December 2026).

- [Live app](https://main.d3aeha51twbtys.amplifyapp.com)
- [Demo video](https://www.youtube.com/watch?v=eTcipuWURIU)

## How it works

![Serverless architecture on AWS: Amplify, API Gateway, Lambda, Step Functions, S3 and DynamoDB](docs/architecture/winter-hacks/01-system.png)

![How a video becomes a recipe: prepare, listen, watch, resolve, measure, compose, publish](docs/architecture/winter-hacks/02-workflow.png)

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

## How we used AWS

**AWS open source:** We used Strands Agents to build model-powered parts of the recipe pipeline and AWS CDK to define and deploy the cloud infrastructure.

**AWS services:** The React/TypeScript frontend is hosted on AWS Amplify Hosting. Amazon Cognito handles sign-in, and Amazon API Gateway protects the recipe API. Videos upload directly to private Amazon S3 using presigned links. AWS Step Functions orchestrates AWS Lambda functions that prepare video with ffmpeg, run Amazon Transcribe for timestamped speech, and call Claude Haiku and Sonnet through Amazon Bedrock to analyze frames and interpret cooking steps. Code checks the model’s output against the evidence before publishing. Amazon DynamoDB stores recipes and edits, and Amazon CloudWatch monitors workflow failures.

## How well it works

A recipe you can't trust is worse than no recipe. So we ran the full pipeline three times on the same 3 min 48 s Cucumber poha
video, in Hindi, and scored every run against notes we wrote by hand.

| | Result |
|---|---|
| Ingredients: every food that went in was found, and none was made up | **100%** in all 3 runs |
| Amounts: what she said out loud is what the recipe says | **100%** in all 3 runs |
| Steps: each food is in the step where it really went in | **100%** in all 3 runs |
| Hard cases: she forgets a food, says it early, gives two amounts, or a model makes one up | **24 of 24** handled |
| All 18 checks on a run, strict ones included | **12, 14 and 17** passed |
| Average model cost and time for the video, without transcription | **$0.50**, under 2 minutes |

**What it gets right every time is what she cooked and how much she said. What still slips is timing:** the exact second of some
pours, and cuts inside long sentences. That is why every amount and step links back to her video, and anything can be corrected.

**How far to trust these numbers.** This is one video, and we built the engine while looking at it. The hard cases use scripted model
answers, so they test our code and not the models. Amounts estimated from the picture were not checked against a scale.
The scores are in [`evals/runs/poha.json`](evals/runs/poha.json). Rerun them, and the hard cases, for free with `python evals/suite.py`.

## Measured offline

`python evals/bench.py` is free and runs in seconds. It reads spoken amounts in ten languages and plays 15 scripted kitchens
through the real code, with scripted model answers. So it measures our code, not the models.

| | Before 20 December | Now |
|---|---|---|
| 72 phrases written by a model that never saw our word lists | 8 right, 4 misread | 72 right (67 at first sight) |
| Amounts right in the kitchens | 8 of 17 (14 kitchens) | 17 of 19 (15 kitchens) |
| Wrong amounts shown as certain | 4 | 0 (the other 2 become questions) |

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
