# Changelog

## [1.0.0](https://github.com/clintgalendez/casewake/releases/tag/v1.0.0) · 2026-12-29

First public release.

- Create and retrieve person and business cases using retry-safe intake keys.
- Dispatch checks with bounded retries and recoverable SQLite leases.
- Authenticate signed results, deduplicate events and preserve the first outcome.
- Resolve referrals with fixed reason codes and inspect a role-restricted timeline.
- Run a synthetic two-case demo or a persistent local API with an authenticated simulator.
- Verify formatting, strict types, regression tests and installed wheel imports in CI.

The simulator models a custom provider protocol. Production vendor integrations, identity evidence handling and automated reconciliation are outside this release.
