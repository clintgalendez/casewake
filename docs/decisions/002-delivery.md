# 002 · Let the case row carry dispatch intent

Accepted for v1.0.0

## Context

A process can die after committing intake or after the provider accepts work. A result may arrive before the request completes. Retrying blindly risks duplicate verification requests and late writes.

## Decision

Commit a queued case and its first audit entry together. Acquire a short SQLite write transaction to increment the attempt number and lease the row. Release the transaction before HTTP. Each attempt uses the same case ID as the provider key. Update the row only if the same attempt still owns a queued case.

| Existing state | Input | Outcome |
| --- | --- | --- |
| queued | 202 | pending |
| queued | transport error, 408, 429 or 5xx | retry after 2 then 4 seconds, fail on attempt 3 |
| queued | other response | failed |
| queued, attempted | lease expires after 30 seconds | reclaim or fail if all attempts are spent |
| queued, attempted or pending | first valid result | review, approved or declined |
| review | reviewer reason | approved or declined |
| review, approved, declined or failed | new provider event | log and ignore |
| any | exact event replay | acknowledge without another audit entry |

A single transaction inserts the event identity, applies any decision and records the audit action. Reusing an event ID with a different result is a conflict. The first accepted provider result is authoritative. A provider that issues corrections would need versioned events and an escalation policy.

## Consequences

The worker may send more than once. Safe retry depends on the provider honoring its key. The retry budget includes abandoned leases. An exhausted request is a technical failure, distinct from a decline. A lost callback needs reconciliation. Backoff is deterministic so the demo can be reproduced. At higher volume, add jitter and respect provider retry hints.
