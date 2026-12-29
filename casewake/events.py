import hmac
from pathlib import Path
from typing import Literal
from uuid import UUID

from pydantic import UUID4, BaseModel, ConfigDict

from casewake.store import Conflict, get_case, record, transaction


class Event(BaseModel):
    model_config = ConfigDict(extra="forbid")
    event_id: UUID4
    case_id: UUID
    result: Literal["approved", "declined", "review"]


def signature(secret: str, timestamp: str, body: bytes) -> str:
    message = timestamp.encode() + b"." + body
    return hmac.digest(secret.encode(), message, "sha256").hex()


def authentic(secret: str, timestamp: str, supplied: str, body: bytes, now: int) -> bool:
    if len(timestamp) != 10 or not timestamp.isascii() or not timestamp.isdecimal():
        return False
    expected = signature(secret, timestamp, body)
    return abs(now - int(timestamp)) <= 300 and hmac.compare_digest(
        expected.encode(), supplied.encode()
    )


def receive(path: Path, event: Event, now: int) -> str:
    with transaction(path) as db:
        case = get_case(db, event.case_id)
        previous = db.execute(
            "SELECT case_id, result FROM events WHERE id=?", (str(event.event_id),)
        ).fetchone()
        if previous:
            if previous["case_id"] != str(case.id) or previous["result"] != event.result:
                raise Conflict
            return "duplicate"
        if not case.attempts:
            raise Conflict

        db.execute(
            "INSERT INTO events(id, case_id, result) VALUES (?, ?, ?)",
            (str(event.event_id), str(case.id), event.result),
        )
        if case.status not in ("queued", "pending"):
            record(db, case.id, now, "provider", "late_result_ignored")
            return "ignored"
        db.execute("UPDATE cases SET status=? WHERE id=?", (event.result, str(case.id)))
        record(db, case.id, now, "provider", event.result)
        return "applied"
