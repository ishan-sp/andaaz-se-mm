# AWS Winter Hacks handoff · 19 December 2026

Andaaz Se is deployed and the submission materials are ready to review. **The
entry has not been submitted.** The team’s target is **20 December, 18:00 IST**;
the published deadline in the event brief is midnight IST at the end of 20 December.

> Later work is in [ANDAZ_SE_IMPROVEMENTS.md](../ANDAZ_SE_IMPROVEMENTS.md), with current test results and deployment status. The status
> tables below are from 19 December. Since then the repository has been made public, the engine was replaced (see
> [FINAL_ARCHITECTURE.md](architecture/FINAL_ARCHITECTURE.md)), and guests can open two example recipes.

## Links

- [Live app](https://main.d3aeha51twbtys.amplifyapp.com)
- [Public demo video (1:58)](https://main.d3aeha51twbtys.amplifyapp.com/demo/andaaz-se.mp4)
- [Repository](https://github.com/ishan-sp/andaaz-se-mm) · private at handoff
- [Submission writeup and setup](../README.md)
- [Implementation plan](superpowers/plans/2026-12-17-andaaz-se.md) · original
  tasks and scope; this handoff reflects the actual status

## First thing tomorrow

1. **Open the live app on a physical phone and sign in with a test Cognito
   account.** Upload the 28-second licensed clip, wait for the recipe, play an
   evidence clip, answer an Ask Dadi question, and reload to check that the
   answer is still **Confirmed**. Delete that test recording and confirm it is
   gone from **My recipes**. A new upload invokes paid services; use a short
   clip and get the go-ahead before running it. If the existing smoke-test
   recording is still available, use it to check playback and saving first.
2. **Make the repo accessible to the judges.** Ishan owns the repo; Vishal’s
   GitHub account has write access only. Confirm both teammates’ event
   eligibility and student verification. Check the repo and demo links in a
   signed-out browser.
3. **Submit in the event portal.** Use the repo, the README writeup, and the demo
   link above. Keep the submission receipt. Tag `g2` only after the physical-phone
   check passes.

The test source is [Gajar Ka Halwa Recipe by Farheen cooking 4u](https://www.youtube.com/watch?v=_HfYwMJ8RAw),
listed on YouTube as Creative Commons Attribution. The excerpt used in the
smoke test starts at 0:58 and ends at 1:26. On Vishal’s machine, the clip is
`~/Desktop/gajar-ka-halwa-28s.mp4` and the demo is `~/Desktop/Andaaz-Se-demo.mp4`.
Neither file is in Git. The demo replays the live-generated recipe and shows an
illustrative correction in preview mode; it does not show a live saved answer.

## Task status

> The engine rows below describe v1. The [v2 engine](superpowers/plans/2026-12-19-engine-v2.md) replaced it on 19 December; see the README for its measured run.

| Tasks | Status at handoff |
|---|---|
| **0–2 · Accounts, spikes, contracts** | Shared contracts, live Bedrock spike, and Transcribe fixture are in place. A real cooking clip also reached Transcribe successfully. Both teammates’ eligibility, student verification, credit request, budget alert, and individual AWS access have not all been verified here. Repo visibility is still pending. |
| **3–7 · Infrastructure, media, transcription, agents, recipe verification** | Deployed and exercised by the 28-second smoke run. The gesture reader has not been evaluated for quantity accuracy on real footage. The Heard check validates the cue type, not numeric equality. The 20-minute performance target is unverified on real footage. |
| **8–11 · Recipe API, app shell, evidence, workflow** | API and web implementation are deployed. A signed-in upload ran through Prepare, Transcribe, Understand, and Publish. Understand runs Strands inside Lambda; the AgentCore entry point exists but is not the deployed execution path. |
| **12 · Hardening** | CI, JWT routes, per-user storage, processing quotas, workflow retry protection, CSP, and the CloudWatch failure alarm are in place. Automated tests cover key invalid inputs and races. A separate security review and the full manual hardening checklist have not been signed off. |
| **13 · Hosted web / G2** | Amplify Hosting, hosted-only S3/API CORS, Cognito, uploads, stage polling, signed video, and Ask Dadi are deployed. Signed-out browser checks passed. The full signed-in flow on a physical phone and the `g2` tag are still open. |
| **14 · Measures and cook-along** | Saved measures, step timer, and photo comparison are deployed. User isolation and the comparison endpoint passed offline tests. A live photo comparison was not run. |
| **15 · 3D landing** | Procedural pan and spoon load on demand with a static fallback, without downloaded models or animations that depend on motion. The 360 px browser check passed. Mobile Lighthouse scored **97** on the production **sample recipe** route. |
| **16 · Evaluation** | `python evals/run.py` reproduces the recorded metrics. One real run took **59.35 seconds**, produced four steps and one Ask Dadi question, and left **2/2** ingredient amounts Unknown. A separate CueSpotter replay matched **4/5** gold spans. No comparable structured numeric ranges were produced, so range coverage is unmeasured. |
| **17 · Submission** | README writeup and public video are ready; an unauthenticated browser loaded the video and reported 117.65 seconds. The private repo and the unsubmitted entry remain open. |

## Deployment and verification

- AWS stack: `andaaz`, `ap-south-1`. The last stack update reached
  `UPDATE_COMPLETE`, and Amplify `main` job 1 reached `SUCCEED`. The deployed
  API has nine JWT-protected routes and an `ExecutionsFailed` alarm. The
  Amplify origin is the only allowed browser upload origin; local fixture mode
  still works without AWS.
- The feature batch passed **54 backend**, **16 infrastructure**, **7 web
  unit**, and **6 browser tests**, plus the production web build. The
  paid Bedrock integration test was excluded from that offline run.
  [GitHub Actions passed on `74049b1`](https://github.com/ishan-sp/andaaz-se-mm/actions/runs/50365429421).
- When an approved stack update is needed, preserve `-c hosting=true` on
  `cdk deploy`. To publish a new web build **without dropping the demo link**,
  run `python infra/publish_web.py --demo /path/to/Andaaz-Se-demo.mp4` from the
  repo root with the backend environment active and `npm ci` already run in
  `web/`. The script reads the public frontend configuration from stack
  outputs. See the [README](../README.md) for setup and [repo rules](../CLAUDE.md)
  for cost and cloud-access constraints.
