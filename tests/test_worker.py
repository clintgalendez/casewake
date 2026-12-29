import json
from pathlib import Path
from uuid import uuid4

import httpx
import pytest

from casewake.store import Case, Intake, get_case, initialize, onboard, transaction
from casewake.worker import claim, tick


@pytest.fixture
def case(tmp_path: Path) -> Case:
    path = tmp_path / "work.sqlite"
    initialize(path)
    return onboard(path, uuid4(), Intake(kind="business", subject_ref=uuid4()), 0)[0]


def test_timeout_and_throttling_reuse_provider_key(tmp_path: Path, case: Case) -> None:
    path = tmp_path / "work.sqlite"
    keys: list[str] = []

    def provider(request: httpx.Request) -> httpx.Response:
        keys.append(request.headers["Idempotency-Key"])
        assert json.loads(request.content)["subject_ref"] == str(case.subject_ref)
        if len(keys) == 1:
            raise httpx.ReadTimeout("lost acknowledgement")
        return httpx.Response(429 if len(keys) == 2 else 202)

    with httpx.Client(base_url="https://test", transport=httpx.MockTransport(provider)) as http:
        assert tick(path, http, lambda: 0)
        assert not tick(path, http, lambda: 1)
        assert tick(path, http, lambda: 2)
        assert not tick(path, http, lambda: 5)
        assert tick(path, http, lambda: 6)
        assert not tick(path, http, lambda: 60)
    assert keys == [str(case.id)] * 3
    with transaction(path) as db:
        assert get_case(db, case.id).status == "pending"


@pytest.mark.parametrize(("code", "attempts"), [(422, 1), (503, 3)])
def test_failed_requests_stop(tmp_path: Path, case: Case, code: int, attempts: int) -> None:
    path = tmp_path / "work.sqlite"
    transport = httpx.MockTransport(lambda _: httpx.Response(code))
    with httpx.Client(base_url="https://test", transport=transport) as http:
        for clock in (lambda: 0, lambda: 2, lambda: 6, lambda: 20):
            tick(path, http, clock)
    with transaction(path) as db:
        result = get_case(db, case.id)
        assert (result.status, result.attempts) == ("failed", attempts)


def test_abandoned_leases_are_bounded(tmp_path: Path, case: Case) -> None:
    path = tmp_path / "work.sqlite"
    for now in (0, 30, 60):
        with transaction(path) as db:
            assert claim(db, now)
            assert claim(db, now + 29) is None
    with transaction(path) as db:
        assert claim(db, 90) is None
        assert get_case(db, case.id).status == "failed"
