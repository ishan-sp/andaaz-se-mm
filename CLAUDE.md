# Andaaz Se

Plan: `docs/superpowers/plans/2026-12-17-andaaz-se.md`. Design: `docs/superpowers/specs/2026-12-17-andaaz-se-design.md`.

## Cost rules (the project is paid out of pocket)

- Spend a few dollars at most. Develop and test offline with stubbed agents.
- Ask before: deploying, processing a whole video, running a batch of model calls, or creating anything that bills over time. State the estimated cost.
- Never create NAT gateways, EC2, RDS, load balancers, provisioned throughput, provisioned concurrency or customer-managed KMS keys.
- Live checks use tiny inputs. Delete temporary resources afterwards.
- AWS MCP server stays read-only. Do not touch resources that are not tagged or named `andaaz`.
