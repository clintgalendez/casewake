# Local API guide

Use only synthetic UUIDs. Start with `make serve` and the business intake example in the [README](../README.md). All times are Unix seconds. Requests with operator credentials use `Authorization: Bearer <token>`. The simulator and the webhook receiver use separate credentials.

| Method and path | Caller | Behavior |
| --- | --- | --- |
| GET /health | Public | Liveness only |
| POST /cases | Intake | 201 on creation, 200 on exact replay, 409 on key conflict |
| GET /cases/{id} | Intake, reviewer | Status, attempt count, kind and opaque identifiers |
| GET /reviews | Reviewer | Oldest created cases in review, with `limit` from 1 to 100, default 25 |
| POST /cases/{id}/decision | Reviewer | Resolve a referral once. Returns 409 outside review |
| GET /cases/{id}/audit | Auditor | At most 100 entries after the supplied sequence |
| POST /webhooks/verification | Provider | Authenticate and record a result |

Missing credentials return 401 and wrong roles return 403 on well-formed requests. Unknown cases return 404. Validation failures return 422 without echoing submitted values. The API attaches `X-Request-ID` for log correlation. Use the same intake key after an ambiguous timeout.

## Intake and review

`POST /cases` requires a UUIDv4 `Idempotency-Key` header, a `kind` of `person` or `business` and a UUIDv4 `subject_ref`. The reference stands for a record held outside Casewake. The key is unique across the local database. A fresh key creates another check, even for the same reference.

To finish the README example, copy the case ID from the review queue. In the same shell run the following commands after replacing the placeholder.

```sh
id='replace-with-case-id'
curl -sS "$base/cases/$id/decision" \
  -H "Authorization: Bearer $REVIEWER_TOKEN" \
  -H 'Content-Type: application/json' \
  -d '{"reason":"evidence_confirmed"}'
curl -sS "$base/cases/$id/audit?after=0" \
  -H "Authorization: Bearer $AUDITOR_TOKEN"
```

`evidence_confirmed` approves. `evidence_mismatch` and `insufficient_evidence` decline. Free text is rejected. Two concurrent decisions cannot both succeed. Pass the last returned `sequence` as `after` for the next page. Sequence values are global so gaps are expected.

## Synthetic provider contract

The worker posts `case_id`, `kind` and `subject_ref` to the simulator's `/checks` endpoint using `PROVIDER_TOKEN` as a bearer credential. The case ID doubles as its stable `Idempotency-Key`. A 202 acknowledges submission. A person receives approval. A business receives a 503 once per key, then a referral. Both paths send the event twice to exercise redelivery.

A callback body looks like this.

```json
{"event_id":"07c912dc-0a13-47a2-9599-faa4614edd68","case_id":"73c189cb-1d4d-47a4-8aa8-663f2d8e2af6","result":"review"}
```

- Send the ten-digit Unix timestamp in `X-Timestamp`. The receiver accepts a clock difference of up to 300 seconds in either direction.
- Sign the timestamp's ASCII bytes, a literal period and the exact body bytes with HMAC-SHA256 using `WEBHOOK_SECRET`. Send lowercase hex in `X-Signature`. [The test signer](../tests/test_events.py) provides an example.
- Maximum body size is 8192 bytes. Oversized events return 413. Missing, invalid or stale authentication returns 401.
- Results are `review`, `approved` or `declined`. An accepted delivery returns 200 with `delivery` set to `applied`, `duplicate` or `ignored`. A reused event ID with a different case or result returns 409, as does an event before the first dispatch attempt.
- On redelivery after the timestamp window, sign a new timestamp with the same event identity. Never send identity documents, names or free-form provider notes.

## Local operations

`make serve` uses [environment settings](../.env.example). It generates independent random secrets only if `.env` is absent. If configuring manually, set five distinct high-entropy ASCII values of at least 32 characters without spaces. Choose two different free loopback ports. Use a local filesystem for SQLite.

After an interrupted dispatch, restart the service with the same database. The worker can reclaim a queued attempt after 30 seconds. For a failed or indefinitely pending case, inspect the audit history and reconcile with the provider before creating new work. There is no automated reconciliation or administrative override in this release.
