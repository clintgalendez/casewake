# 003 · Minimize stored data and isolate callers

Accepted for v1.0.0

## Context

The case service only needs to route checks and retain evidence of transitions. Raw provider payloads and reviewer notes would increase the chance of retaining personal data.

## Decision

Store opaque references, decision codes, attempts and a role-level audit trail. Reject unknown model fields. Log route templates, request IDs, statuses and coarse worker outcomes. Suppress default access logs in the supplied server. Use separate random bearer credentials for intake, review, audit and provider submission. Verify callbacks over the original bytes with a fifth secret and a freshness check.

## Consequences

This is a single-tenant exercise. Anyone with the same role token has the same authority. References can be linkable, even when they look random. Protect the SQLite files and secrets and use synthetic inputs only. SQLite triggers guard against ordinary audit edits but a database owner can bypass them. A real service would need per-person identity, record-level authorization, independent audit storage, encrypted transport and storage, request limits, key rotation and an explicit deletion policy.
