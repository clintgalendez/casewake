# 001 · Build a case service around an external identity reference

Accepted for v1.0.0

## Context

The highest priority is a reliable handoff between onboarding, verification and manual review. The following ranking shaped the scope.

1. Model individual and business cases, with a provider request and signed asynchronous result.
2. Separate intake, review and audit access. Keep sensitive evidence outside the service.
3. Demonstrate failures, repeated delivery and concurrency with reproducible tests.
4. Make relational persistence, typed API boundaries and automated delivery easy to inspect.
5. Keep vendor-specific details replaceable until sandbox credentials and a specific contract are available.

## Decision

Use Python 3.15, FastAPI and Pydantic for typed request boundaries, SQLite for transactions and HTTPX for real loopback requests. A synchronous worker and separate callback handler make the race between delivery and acknowledgement observable. Use a small simulator so a fresh clone can exercise both outcomes without external accounts. The deliverable is an API with a command-line walkthrough. A browser client and hosted deployment would add no coverage to the core handoff.

## Consequences

One SQLite file keeps setup short and enables reproducible recovery tests. SQLite serializes writes, so this design targets one host. The simulator models orchestration only. There is no document capture, screening, jurisdictional policy or vendor certification. The provider's in-memory deduplication lasts for the simulator process.
