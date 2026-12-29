# Casewake

[![CI](https://github.com/clintgalendez/casewake/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/clintgalendez/casewake/actions/workflows/ci.yml)

Casewake tracks individual (KYC) and business (KYB) onboarding when a verification provider is slow, unavailable, or sends the same result twice. Intake returns a case ID immediately. A worker delivers the request, a signed event records the outcome, and reviewers resolve referrals.

**Try the failure path.** The local provider returns a 503 on the first business check. On retry it delivers the same referral twice, before acknowledging the request. The timeline should show one referral and one decision.

This is a backend exercise for synthetic references. It performs no identity checks or AML screening. The provider is a local simulator with a custom contract.

## Quick start

Install [uv](https://docs.astral.sh/uv/) and Make on macOS or Linux. CI uses uv 0.14.0. uv can fetch Python 3.15 and the locked packages on first use.

```sh
git clone https://github.com/clintgalendez/casewake.git
cd casewake
make demo
```

The demo starts two loopback HTTP servers on ephemeral ports, submits two synthetic cases, resolves the referral and prints their histories. It removes the temporary database on exit. No account or API credentials are needed.

```jsonl
{"kind": "person", "status": "approved", "attempts": 1, "audit": ["created", "dispatch", "approved"]}
{"kind": "business", "status": "approved", "attempts": 2, "audit": ["created", "dispatch", "retry_scheduled", "dispatch", "review", "approved.evidence_confirmed"]}
```

Run `make check` for locked installation, Ruff lint and formatting, strict mypy, pytest and package builds. Use `uv run --locked pytest -q tests/test_events.py` to isolate webhook races. The suite needs permission to bind localhost sockets. No vendor network access is needed.

## Explore the API

Run `make serve` to keep the API, worker and simulator running. On first use it creates a local `.env` with random credentials. See [.env.example](.env.example) for optional port and database settings. Defaults are 8100 for the API, 8101 for the simulator and `casewake.sqlite` for storage. Ctrl+C lets the current attempt finish before both servers close. Use a second shell in the checkout for the following example with the generated defaults.

```sh
. ./.env
base=http://127.0.0.1:8100
curl -sS "$base/cases" -H "Authorization: Bearer $INTAKE_TOKEN" \
  -H 'Content-Type: application/json' \
  -H 'Idempotency-Key: 7dbfd7de-1816-409f-9fd9-5c71a6d332bb' \
  -d '{"kind":"business","subject_ref":"86a9a214-49b7-4cc1-aa63-6c37cc90c5eb"}'
# Allow a few seconds for the scheduled retry.
sleep 4
curl -sS "$base/reviews" -H "Authorization: Bearer $REVIEWER_TOKEN"
```

Repeat the POST with the same key and body to retrieve the existing case. Change the body under that key to see a conflict. Use fresh UUIDv4 values for a new example. [The API guide](docs/api.md) walks through resolution, audit retrieval and callback verification. The running service exposes its schema at `/openapi.json`.

## Architecture

Python 3.15, FastAPI, Pydantic, SQLite, HTTPX and Uvicorn. The API and worker share a database file. One queued row represents both a case and its intent to dispatch. A write transaction always ends before a network call begins.

```mermaid
flowchart LR
    I[Intake] -->|Create or fetch| A[Case API]
    A -->|Case and audit| D[(SQLite)]
    D -->|Due work| W[Worker]
    W -->|Check with stable key| P[Local provider]
    P -->|Signed event| A
    W -->|Conditional update| D
    R[Reviewer] -->|Queue and decisions| A
    U[Auditor] -->|Timeline| A
```

A callback can win the race with the HTTP response. The worker only updates a still-queued case with the same attempt number. The event ID, outcome and audit write commit together. [Delivery decisions](docs/decisions/002-delivery.md) describe crash recovery and the limits of this guarantee.

## Project structure

- [casewake/](casewake/) contains the API, persistence, delivery worker and local simulator.
- [tests/](tests/) covers state transitions, concurrent requests, rollback and real HTTP delivery.
- [docs/](docs/) contains the protocol and [architecture decisions](docs/decisions/).
- [.github/](.github/) holds the verification workflow, dependency policy and contribution templates.

## Skills demonstrated

| Skill | Implementation | Evidence |
| --- | --- | --- |
| Onboarding and relational consistency | [Intake transaction](casewake/store.py) | [Concurrent retries and rollback](tests/test_store.py) |
| Provider integration and failure recovery | [Leased worker](casewake/worker.py) | [Timeouts, rejection and exhaustion](tests/test_worker.py) |
| Webhook verification and ordering | [Event processing](casewake/events.py) | [Early, stale and repeated events](tests/test_events.py) |
| Role separation and data minimization | [HTTP boundary](casewake/api.py) | [Authorization and log redaction](tests/test_api.py) |
| Case review and audit history | [Decision transaction](casewake/review.py) | [Competing reviewers](tests/test_review.py) |
| End-to-end testing and delivery | [Local provider](casewake/simulator.py) | [Loopback test](tests/test_demo.py) and [CI](.github/workflows/ci.yml) |

## Trade-offs and next steps

- SQLite keeps the demo self-contained and serializes writers. For multiple hosts, move leases and event uniqueness to PostgreSQL and test contention.
- A missing callback can leave an accepted case pending. Add a reconciliation job that queries the provider by stable case ID, and an operator path for failed dispatches.
- Shared role credentials identify a role only. A deployment would need individual identities, tenant scoping, secret rotation, explicit retention rules and independent audit storage.
- The simulator keeps its event keys in memory. Validate the real provider's retry, signature and ordering contract in a sandbox before replacing it. Keep real identity data out of this project.

See [contributing](CONTRIBUTING.md), [release history](CHANGELOG.md) and the [MIT license](LICENSE).
