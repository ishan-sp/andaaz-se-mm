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

Shared, change together: `backend/src/andaaz/contracts.py`, `web/src/lib/types.ts`.

The engine replaced `pipeline.py`, `verify.py` and `agents/{cues,gesture,compose}.py`. Plan: `docs/superpowers/plans/2026-12-19-engine-v2.md`.
The API and web app should read recipes through `engine/view.py` (`TimelineView`) and change them through `engine/corrections.py`.
B replaces the placeholder `/health` Lambda in `infra/stack.py` by asking A.

## Working rules

- Test first. Offline tests: `cd backend && pytest`, `cd infra && pytest`.
- Commit after green tests and push to `main`. Pull before you start.
- Never commit secrets, account IDs, footage or `.claude/`.
