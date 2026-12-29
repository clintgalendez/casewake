from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from casewake.config import Settings
from casewake.events import Event, receive
from casewake.review import Decision, resolve
from casewake.store import Case, Conflict, Intake, onboard, transaction
from casewake.worker import claim


@pytest.fixture
def referral(config: Settings, client: TestClient) -> Case:
    case, _ = onboard(config.database, uuid4(), Intake(kind="business", subject_ref=uuid4()), 1)
    with transaction(config.database) as db:
        assert claim(db, 2)
    receive(config.database, Event(event_id=uuid4(), case_id=case.id, result="review"), 3)
    return case


def test_separation_of_duties(client: TestClient, config: Settings, referral: Case) -> None:
    url = f"/cases/{referral.id}"
    reason = {"reason": "evidence_mismatch"}
    client.headers["Authorization"] = f"Bearer {config.intake}"
    assert client.get("/reviews").status_code == 403
    assert client.post(url + "/decision", json=reason).status_code == 403
    client.headers["Authorization"] = f"Bearer {config.reviewer}"
    assert client.get("/reviews?limit=101").status_code == 422
    assert client.get("/reviews").json()[0]["id"] == str(referral.id)
    assert client.post(url + "/decision", json={"reason": "free text"}).status_code == 422
    assert client.post(url + "/decision", json=reason).json()["status"] == "declined"
    assert client.get("/reviews").json() == []
    assert client.post(url + "/decision", json=reason).status_code == 409
    assert client.get(url + "/audit").status_code == 403
    client.headers["Authorization"] = f"Bearer {config.auditor}"
    assert client.post(url + "/decision", json=reason).status_code == 403
    entries = client.get(url + "/audit")
    assert str(referral.subject_ref) not in entries.text
    assert [row["action"] for row in entries.json()] == [
        "created",
        "dispatch",
        "review",
        "declined.evidence_mismatch",
    ]
    assert client.get(url + "/audit?after=3").json() == entries.json()[3:]


def test_competing_reviews_have_one_winner(config: Settings, referral: Case) -> None:
    def attempt(decision: Decision) -> bool:
        try:
            resolve(config.database, referral.id, decision, 4)
        except Conflict:
            return False
        return True

    choices = [Decision(reason="evidence_confirmed"), Decision(reason="evidence_mismatch")]
    with ThreadPoolExecutor(2) as pool:
        assert sum(pool.map(attempt, choices)) == 1
