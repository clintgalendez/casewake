import sqlite3
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from uuid import uuid4

import pytest

from casewake.store import Conflict, Intake, initialize, onboard, transaction


def test_concurrent_replays_share_one_dispatch(tmp_path: Path) -> None:
    path = tmp_path / "cases.sqlite"
    initialize(path)
    data = Intake(kind="business", subject_ref=uuid4())
    key = uuid4()
    with ThreadPoolExecutor(4) as pool:
        results = list(pool.map(lambda _: onboard(path, key, data, 12), range(8)))
    assert sum(created for _, created in results) == 1
    assert len({case.id for case, _ in results}) == 1
    with pytest.raises(Conflict):
        onboard(path, key, Intake(kind="person", subject_ref=data.subject_ref), 13)
    with transaction(path) as db:
        assert db.execute("SELECT count(*) FROM audit").fetchone()[0] == 1
        assert db.execute("SELECT due FROM cases WHERE status = 'queued'").fetchone()[0] == 12
        with pytest.raises(sqlite3.IntegrityError):
            db.execute("DELETE FROM audit")


def test_audit_failure_rolls_back_dispatch(tmp_path: Path) -> None:
    path = tmp_path / "cases.sqlite"
    initialize(path)
    with transaction(path) as db:
        db.execute("""CREATE TRIGGER unavailable BEFORE INSERT ON audit
                      BEGIN SELECT RAISE(ABORT, 'offline'); END""")
    with pytest.raises(sqlite3.IntegrityError):
        onboard(path, uuid4(), Intake(kind="person", subject_ref=uuid4()), 0)
    with transaction(path) as db:
        assert db.execute("SELECT count(*) FROM cases").fetchone()[0] == 0
