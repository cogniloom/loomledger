# Contributing

Open an issue with a minimal synthetic example. Never include a real note,
token or database. Report sensitive problems privately to the maintainers.

Use Python 3.11+ and uv. Run these checks before opening a pull request.

```sh
uv sync --locked
uv run ruff check src tests
uv run ruff format --check src tests
uv run pytest -q
uv build
```

The integration tests use an ephemeral loopback port. Include regression
tests for access control, concurrent edits and migrations where applicable.
Contributions are licensed under Apache-2.0.
