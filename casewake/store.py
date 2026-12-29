"""SQLite boundaries. The queued case itself is the durable dispatch intent."""

import sqlite3
from collections.abc import Iterator
from contextlib import closing, contextmanager
from pathlib import Path
from typing import Literal
from uuid import UUID, uuid4

from pydantic import UUID4, BaseModel, ConfigDict

type Status = Literal["queued", "pending", "review", "approved", "declined", "failed"]


class Intake(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: Literal["person", "business"]
    subject_ref: UUID4


class Case(Intake):
    id: UUID
    status: Status
    attempts: int


class Conflict(Exception):
    """A replay changes the original intent or conflicts with the current state."""


class Missing(Exception):
    """No case matches this identifier."""


def initialize(path: Path) -> None:
    with closing(sqlite3.connect(path)) as db:
        db.executescript("""
            PRAGMA journal_mode = WAL;
            CREATE TABLE IF NOT EXISTS cases (
                id TEXT PRIMARY KEY NOT NULL,
                request_key TEXT NOT NULL UNIQUE,
                kind TEXT NOT NULL CHECK (kind IN ('person', 'business')),
                subject_ref TEXT NOT NULL,
                status TEXT NOT NULL CHECK (status IN (
                    'queued', 'pending', 'review', 'approved', 'declined', 'failed'
                )),
                attempts INTEGER NOT NULL DEFAULT 0,
                due INTEGER NOT NULL
            );
            CREATE INDEX IF NOT EXISTS dispatch ON cases(status, due);
            CREATE TABLE IF NOT EXISTS events (
                id TEXT PRIMARY KEY NOT NULL,
                case_id TEXT NOT NULL REFERENCES cases(id),
                result TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS audit (
                sequence INTEGER PRIMARY KEY,
                case_id TEXT NOT NULL REFERENCES cases(id),
                at INTEGER NOT NULL,
                actor TEXT NOT NULL,
                action TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS history ON audit(case_id, sequence);
            CREATE TRIGGER IF NOT EXISTS no_audit_edits BEFORE UPDATE ON audit
                BEGIN SELECT RAISE(ABORT, 'immutable'); END;
            CREATE TRIGGER IF NOT EXISTS no_audit_deletes BEFORE DELETE ON audit
                BEGIN SELECT RAISE(ABORT, 'immutable'); END;
        """)


@contextmanager
def transaction(path: Path, *, write: bool = True) -> Iterator[sqlite3.Connection]:
    with closing(sqlite3.connect(path)) as db, db:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys = ON")
        db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
        yield db


def record(db: sqlite3.Connection, case_id: UUID, now: int, actor: str, action: str) -> None:
    db.execute(
        "INSERT INTO audit(case_id, at, actor, action) VALUES (?, ?, ?, ?)",
        (str(case_id), now, actor, action),
    )


def get_case(db: sqlite3.Connection, case_id: UUID) -> Case:
    row = db.execute(
        "SELECT id, kind, subject_ref, status, attempts FROM cases WHERE id = ?",
        (str(case_id),),
    ).fetchone()
    if row is None:
        raise Missing
    return Case(**row)


def onboard(path: Path, key: UUID, intake: Intake, now: int) -> tuple[Case, bool]:
    with transaction(path) as db:
        row = db.execute("SELECT id FROM cases WHERE request_key = ?", (str(key),)).fetchone()
        if row:
            case = get_case(db, UUID(row["id"]))
            if case.kind != intake.kind or case.subject_ref != intake.subject_ref:
                raise Conflict
            return case, False

        case_id = uuid4()
        db.execute(
            """INSERT INTO cases(id, request_key, kind, subject_ref, status, due)
               VALUES (?, ?, ?, ?, 'queued', ?)""",
            (str(case_id), str(key), intake.kind, str(intake.subject_ref), now),
        )
        record(db, case_id, now, "intake", "created")
        return get_case(db, case_id), True
