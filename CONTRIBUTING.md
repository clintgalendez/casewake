# Contributing to Casewake

Use synthetic UUIDs and local credentials only. Keep documents, webhook bodies, database files and secret values out of Git, bug reports and screenshots.

1. Open an issue with a concrete failure or behavior, scope and acceptance checks.
2. Branch from current `main` using a name such as `fix/23-expired-lease`.
3. Reproduce a bug with a focused test first. Use a temporary database, a controlled clock and HTTPX transport for failures. Keep the loopback test for protocol changes.
4. Run `uv run --locked ruff format .`, `make check` and `make demo`. See the [README](README.md) for prerequisites.
5. Use Conventional Commits. Include `Closes #N`, test evidence and any changes to recovery semantics in the pull request. Record architectural choices in [docs/decisions](docs/decisions/).
6. Inspect the diff, confirm the required `verify` job passed, squash-merge and remove the branch.

For dependency changes, update `uv.lock` with uv and inspect the diff. Keep the pinned build backend and the CI installer aligned. Test upgrades with an empty environment.

Before a release, close the milestone issues, follow the README in a fresh clone, verify the exact main commit in Actions, update the changelog through a pull request and tag the verified revision.
