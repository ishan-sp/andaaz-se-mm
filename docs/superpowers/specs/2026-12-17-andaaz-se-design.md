# Andaaz Se: design

**Event:** AWS Winter Hacks (WeMakeDevs, AWS Builder Center). Opened 17 Dec 2026 08:00 IST, closes midnight IST at the end of 20 Dec. Submit by **20 Dec 18:00 IST**.
**Team:** 2 full-stack builders, about 48 working hours.

## 1. Product

Film dadi cooking. Get a recipe a first-timer can follow, where every line can be traced to the moment she said or showed it.

One-line pitch: **"Thoda sa" is not missing data. It is in her hands.**

| Trust label | Meaning |
|---|---|
| Heard | She said it. The words and clip are attached. |
| Seen | Estimated from her gesture. Shown as a range, with frames. |
| Confirmed | A person answered a question about it. |
| Unknown | We could not tell. We ask. We never invent a number. |

### Features, in cut order

| Tier | Feature |
|---|---|
| P0 | Upload video; multilingual transcript; cue detection; gesture reading; recipe with evidence clips and trust labels |
| P0 | "Ask Dadi" question cards that update the recipe |
| P1 | Dadi's measures (calibrate her katori and spoon once, reuse across recipes) |
| P1 | Cook-along: photograph your pan, compare with how hers looked at that step |
| P1 | Landing page with 3D kitchen scene |
| P2 | In-browser recording; printable family recipe card; recipe in a second language |

Out of scope: live real-time assistant, social features, native apps.

## 2. Judging fit

The five published criteria carry no weights.

| Criterion | Our answer |
|---|---|
| Idea and impact | Family recipes are lost with the person. Built for someone other than the user. |
| Built on AWS | Transcribe, Strands Agents, S3, Bedrock, AgentCore, Step Functions, Lambda, API Gateway, Cognito, DynamoDB, Amplify, CloudWatch, CDK |
| Design and usability | One action per screen; works on a phone; no jargon |
| Execution | One pipeline that works on real footage, with measured accuracy |
| Demo video | Real dadi, real kitchen, the gesture moment on screen (script in the plan) |

Judges see only the repository, video (3 minutes or less) and writeup. There is no live demo.

## 3. Approaches considered

| Approach | Verdict |
|---|---|
| A. Deterministic media pipeline (Step Functions) plus Strands agents for judgement | **Chosen.** Testable, retryable, agentic where it matters. |
| B. One Strands agent with tools doing everything | Slow, unpredictable, hard to debug in 48 hours. |
| C. Lambdas calling Bedrock directly | Drops the agent framework the brief asks for. |

## 4. Architecture

```
React app (Amplify Hosting)
  | Cognito JWT
API Gateway HTTP API -> api Lambda -> DynamoDB
  | presigned POST                 -> StartExecution
  v
S3 media bucket --> Step Functions
                     1 Prepare   (ffmpeg Lambda container: proxy.mp4, audio.flac, a frame every 0.5 s)
                     2 Transcribe (batch, multi-language)
                     3 Understand (Lambda -> AgentCore Runtime)
                     4 Publish   (verify, save recipe)
                     on any error -> MarkFailed
AgentCore Runtime (Strands):
  CueSpotter -> GestureReader (parallel, one per cue) -> Composer <-> Verifier
```

**Why frames are pre-extracted:** the agents need no ffmpeg, "look again" is one S3 read, and audio and frames share one clock because both come from the same proxy.

### Agents

| Agent | Model (inference profile) | Input | Output | Guardrail |
|---|---|---|---|---|
| CueSpotter | `in.anthropic.claude-haiku-4-5-20251001-v1:0` | numbered transcript words | steps and cues as **word index ranges** | Never emits times; code maps index to time, so it cannot invent one |
| GestureReader | `global.anthropic.claude-sonnet-4-6` | cue text, frames, her measures; tool `look_at_frames` | range, unit, confidence, frame times | Low confidence becomes a question; max 2 extra looks |
| Composer | `global.anthropic.claude-sonnet-4-6` | cues and estimates | recipe | May use only supplied evidence |
| Verifier | code first, then Haiku | recipe and evidence | list of violations | At most 2 revisions, then offending numbers become Unknown |
| CookCoach (P1) | Sonnet | learner photo, reference frame, cue text | ready / not yet / cannot tell | Never declares food safe to eat |

Model IDs are configuration. Sonnet 4.6 is used through the **global** profile, so frames may be processed outside India. The consent screen says so. Haiku 4.5 uses the India profile. The 5.5 models are not available to this account.

### The hard part: lining up words and hands

1. Transcribe gives a start and end time for each word.
2. CueSpotter marks vague measures ("thoda sa", "koncham"), pointing words ("itna", "aise", "ivvalavu") and sensory cues ("jab tak lal na ho").
3. Code opens a window from 1.5 s before the first word to 3 s after the last, because hands often move after speech.
4. GestureReader gets 6 frames from the window and may request more, earlier or later.
5. It estimates in her units if calibrated, otherwise in rough household units, always as a range.
6. Confidence under 0.6, or no vessel or hand visible, produces an "Ask Dadi" card with the clip.

Narrator-and-cook overlap, silent gestures and off-camera actions are known limits. They surface as Unknown.

### Languages

Transcribe multi-language identification with up to 5 options chosen by the user (default `hi-IN`, `en-IN`). Also offered: `ta-IN te-IN bn-IN mr-IN gu-IN kn-IN ml-IN pa-IN`. A custom vocabulary of kitchen words per language is P1. **Only Hindi+English gets tested end to end**, plus one other language if a speaker is available. The writeup says exactly which.

## 5. Data

DynamoDB, one table, on demand.

| PK | SK | Content |
|---|---|---|
| `USER#{sub}` | `RECIPE#{id}` | title, status, languages, version, recipe JSON |
| `USER#{sub}` | `MEASURE#{name}` | her vessel or spoon, millilitres |

Keying by the signed-in user makes reading another family's recipe structurally impossible.

S3 keys: `raw/{sub}/{id}/source`, `work/{sub}/{id}/(proxy.mp4|audio.flac|transcript.json|frames/000123500.jpg)`.

Status: `CREATED -> PROCESSING -> READY | FAILED`.

## 6. API

All routes need a Cognito JWT.

| Method and path | Body | Returns |
|---|---|---|
| `POST /recipes` | `{title, languages[], consent: true}` | `{recipeId, upload: {url, fields}}` |
| `POST /recipes/{id}/process` | none | `202`; `409` if already running |
| `GET /recipes` | | list |
| `GET /recipes/{id}` | | status, recipe, signed proxy and frame URLs |
| `GET /recipes/{id}/making` | | what the engine did: calls, scores, frames |
| `POST /recipes/{id}/answers` | `{questionId, low, high, unit, version}` | updated recipe; `409` if version is stale |
| `POST /recipes/{id}/coach` (P1) | `{stepId, imageBase64}` | `{verdict, advice}` |
| `DELETE /recipes/{id}` | | removes S3 objects and the item |
| `PUT /measures/{name}` (P1) | `{millilitres}` | saved measure |

## 7. Security and privacy

- Buckets: Block Public Access, TLS-only, server-side encryption, raw and work objects expire after 30 days.
- Upload: presigned POST with a server-chosen key, `video/*` type and 1 GB limit, 10-minute expiry. Videos over 20 minutes are rejected in Prepare.
- Downloads: signed URLs, 15 minutes.
- IAM: one role per function, scoped to its prefixes and model ARNs.
- Transcript and video are untrusted input. Agents have no write, network or delete tools; output must match a schema.
- ffmpeg runs on untrusted files: no shell, fixed arguments, local-file protocol only, timeout.
- Abuse and cost: API throttling, 5 processing runs per user per day, AWS Budgets alarm.
- Consent from the person filmed, recorded before upload. Delete removes everything.
- Logs carry IDs and timings, never transcript text or URLs.
- Public repo: no secrets, no family footage, no third-party skill folders.

## 8. Reliability and scale

Services are serverless and stateless. Step Functions retries throttling with backoff. Gesture reads run at most 4 at once. Frame and cue failures degrade to Unknown and do not fail the recipe. Start is idempotent. Edits use a version number. Targets: 20-minute video processed in under 10 minutes. This is a target, not a measurement.

For scale beyond the hackathon (writeup only): per-user queueing, Bedrock quota increases, Transcribe job quota, CDN for media.

## 9. UI direction

Stack: Vite, React, TypeScript, Tailwind, shadcn/ui, Motion, GSAP, Lenis, React Three Fiber with drei, TanStack Query, wavesurfer.js.

Screens: Landing, New recording (consent, languages, upload), Processing (live stage names), Recipe (steps, evidence player, trust labels), Ask Dadi, Cook-along.

3D lives on the landing and processing screens only. It is lazy-loaded, has a static fallback, respects reduced motion, and models stay under 2 MB with a recorded licence. Reference sites you send will set the look; we reproduce style and motion, not their assets, code or branding.

## 10. Measured quality

Hand-label one real video. Report cue recall, how often the true quantity falls inside our range, and the share left Unknown. Put the real numbers in the writeup, good or bad.

## 11. Risks

| Risk | Mitigation |
|---|---|
| No footage | Record by Friday noon, phone on a stand, hands and pan in frame |
| Bedrock access or quota blocked | Request in hour 0 |
| AgentCore deploy fights us | Same package runs inside the Understand Lambda; decide by Fri 22:00 |
| Poor transcription of dialect | Custom vocabulary; Unknown plus Ask Dadi |
| Gesture estimates weak | Ranges, confirmation cards, calibration |
| 3D eats the schedule | P1, starts only after Gate 2 |

## 12. Eligibility check (do first)

Both members: 18+, university student in India, registered, student verification done on Builder Center, one team each. AI tools must be listed in the writeup. Work started before the event does not qualify.
