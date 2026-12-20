# Andaaz Se

Plan: `docs/superpowers/plans/2026-12-17-andaaz-se.md`. Design: `docs/superpowers/specs/2026-12-17-andaaz-se-design.md`.

## Cost rules (the project is paid out of pocket)

- Spend a few dollars at most. Develop and test offline with stubbed agents.
- Ask before: deploying, processing a whole video, running a batch of model calls, or creating anything that bills over time. State the estimated cost.
- Never create NAT gateways, EC2, RDS, load balancers, provisioned throughput, provisioned concurrency or customer-managed KMS keys.
- Live checks use tiny inputs. Delete temporary resources afterwards.
- AWS MCP server stays read-only. Do not touch resources that are not tagged or named `andaaz`.

## Who owns what

Person A is `ishan-sp`. Ask which person you are helping before writing code, and stay in their files.

| Person A: kitchen to understanding (Tasks 3-6, 11, 12, 16) | Person B: recipe to table (Tasks 7-10, 13-15) |
|---|---|
| `infra/`, `evals/`, `backend/src/andaaz/engine/`, `{media,media_handler,transcript,workflow,runtime}.py`, `agents/models.py` | `web/`, `backend/src/andaaz/api/`, `agents/coach.py` |

Shared, change together: `backend/src/andaaz/contracts.py`, `web/src/lib/story.ts`.

How the engine works now: `docs/architecture/FINAL_ARCHITECTURE.md` (`scan.py` watches, `read.py` reads words and pictures together, `align.py` and `settle.py` check them). It replaced `pipeline.py`, `verify.py` and `agents/{cues,gesture,compose}.py`. Plan: `docs/superpowers/plans/2026-12-19-engine-v2.md`.
Screens read one document, the Story (`engine/story.py`, mirrored by `web/src/lib/story.ts`: change both together). Changes go through `POST /recipes/{id}/edits` and `engine/corrections.py`.
`engine/guide.py` (what was laid out, general kitchen help) and `engine/assistant.py` (the one box) never touch steps or amounts by themselves.
Run everything locally, free: `cd backend && python -m andaaz.local`. After changing the Story or the sample: `python -m andaaz.sample ../web/src/lib/fixture.json`.
"How it was made" reads `engine/making.py`, mirrored by `web/src/lib/making.ts`: change both together, then `python -m andaaz.sample_making ../web/public/sample`. `Models.ask` records every call.
B replaces the placeholder `/health` Lambda in `infra/stack.py` by asking A.

## Working rules

- Test first. Offline tests: `cd backend && pytest`, `cd infra && pytest`.
- Commit after green tests and push to `main`. Pull before you start.
- Never commit secrets, account IDs, footage or `.claude/`.
