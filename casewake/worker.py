"""One durable delivery attempt per tick, with no network I/O inside transactions."""

import json
import logging
import sqlite3
from collections.abc import Callable
from pathlib import Path
from time import sleep, time
from uuid import UUID

import httpx

from casewake.config import Settings
from casewake.store import Case, get_case, initialize, record, transaction

LEASE_SECONDS = 30
MAX_ATTEMPTS = 3
logger = logging.getLogger("casewake")


def claim(db: sqlite3.Connection, now: int) -> Case | None:
    row = db.execute(
        """SELECT id FROM cases WHERE status = 'queued' AND due <= ?
           ORDER BY due, id LIMIT 1""",
        (now,),
    ).fetchone()
    if not row:
        return None
    case = get_case(db, UUID(row["id"]))
    if case.attempts >= MAX_ATTEMPTS:
        db.execute("UPDATE cases SET status='failed' WHERE id=?", (str(case.id),))
        record(db, case.id, now, "worker", "lease_exhausted")
        return None
    db.execute(
        "UPDATE cases SET attempts=attempts+1, due=? WHERE id=?",
        (now + LEASE_SECONDS, str(case.id)),
    )
    record(db, case.id, now, "worker", "dispatch")
    return get_case(db, case.id)


def deliver(client: httpx.Client, case: Case) -> int:
    try:
        response = client.post(
            "/checks",
            headers={"Idempotency-Key": str(case.id)},
            json={
                "case_id": str(case.id),
                "kind": case.kind,
                "subject_ref": str(case.subject_ref),
            },
            timeout=5,
        )
    except httpx.TransportError:
        return 0
    return response.status_code


def tick(path: Path, client: httpx.Client, clock: Callable[[], float] = time) -> bool:
    with transaction(path) as db:
        case = claim(db, int(clock()))
    if case is None:
        return False

    code = deliver(client, case)
    now = int(clock())
    retryable = code in (0, 408, 429) or code >= 500
    if code == 202:
        status, action = "pending", "accepted"
    elif retryable and case.attempts < MAX_ATTEMPTS:
        status, action = "queued", "retry_scheduled"
    else:
        status, action = "failed", "exhausted" if retryable else "request_rejected"

    with transaction(path) as db:
        # Fence off a slow worker after a new lease or a racing webhook.
        changed = db.execute(
            """UPDATE cases SET status=?, due=?
               WHERE id=? AND status='queued' AND attempts=?""",
            (status, now + 2**case.attempts, str(case.id), case.attempts),
        ).rowcount
        if changed:
            record(db, case.id, now, "worker", action)
    logger.info(
        json.dumps(
            {
                "dispatch": action if changed else "superseded",
                "attempt": case.attempts,
                "http_status": code or None,
            }
        )
    )
    return True


def run(config: Settings, stopping: Callable[[], bool] = lambda: False) -> None:
    initialize(config.database)
    with httpx.Client(
        base_url=f"http://127.0.0.1:{config.provider_port}",
        trust_env=False,
        headers={"Authorization": f"Bearer {config.provider_token}"},
    ) as client:
        while not stopping():
            if not tick(config.database, client):
                sleep(0.25)


if __name__ == "__main__":
    logging.basicConfig(format="%(message)s")
    logger.setLevel(logging.INFO)
    run(Settings.from_env())
