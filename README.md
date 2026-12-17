# Andaaz Se

Turn a cooking video into a recipe that a first-timer can follow. The recipe
links back to what the cook said or showed, and asks for confirmation when an
amount is unclear.

## Local development

From the repository root, with [uv](https://docs.astral.sh/uv/) installed:

```sh
uv venv --python 3.12
uv pip install -e './backend[test]'
.venv/bin/python -m pytest backend
```

The local suite does not need an AWS account. The live Strands smoke test
requires AWS credentials with Bedrock access in `ap-south-1`:

```sh
ANDAAZ_RUN_AWS_TESTS=1 .venv/bin/python -m pytest backend/tests/test_spike.py -v
```

The smoke test uses `in.anthropic.claude-haiku-5-5` by default. Set `FAST_MODEL`
to use a different inference profile.

- [Design](docs/superpowers/specs/2026-12-17-andaaz-se-design.md)
- [Implementation plan](docs/superpowers/plans/2026-12-17-andaaz-se.md)
