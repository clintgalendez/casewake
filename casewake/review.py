from pathlib import Path
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from casewake.store import Case, Conflict, get_case, record, transaction


class Decision(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reason: Literal["evidence_confirmed", "evidence_mismatch", "insufficient_evidence"]


class Entry(BaseModel):
    sequence: int
    at: int
    actor: str
    action: str


def queue(path: Path, limit: int) -> list[Case]:
    with transaction(path, write=False) as db:
        rows = db.execute(
            """SELECT id, kind, subject_ref, status, attempts FROM cases
               WHERE status='review' ORDER BY rowid LIMIT ?""",
            (limit,),
        )
        return [Case(**row) for row in rows]


def resolve(path: Path, case_id: UUID, decision: Decision, now: int) -> Case:
    with transaction(path) as db:
        if get_case(db, case_id).status != "review":
            raise Conflict
        status = "approved" if decision.reason == "evidence_confirmed" else "declined"
        db.execute("UPDATE cases SET status=? WHERE id=?", (status, str(case_id)))
        record(db, case_id, now, "reviewer", f"{status}.{decision.reason}")
        return get_case(db, case_id)


def history(path: Path, case_id: UUID, after: int) -> list[Entry]:
    with transaction(path, write=False) as db:
        get_case(db, case_id)
        rows = db.execute(
            """SELECT sequence, at, actor, action FROM audit
               WHERE case_id=? AND sequence>? ORDER BY sequence LIMIT 100""",
            (str(case_id), after),
        )
        return [Entry(**row) for row in rows]
