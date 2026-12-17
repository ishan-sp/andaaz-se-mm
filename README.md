# Andaaz Se

Film an elder cooking and get a recipe a first-timer can follow, where every line traces back to the moment they said or showed it.

Built for AWS Winter Hacks (17-20 December 2026). **Work in progress.**

- [Design](docs/superpowers/specs/2026-12-17-andaaz-se-design.md)
- [Implementation plan](docs/superpowers/plans/2026-12-17-andaaz-se.md)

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

## AI tools used

Claude Code, with third-party agent skills.
