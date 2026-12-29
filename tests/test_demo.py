from casewake.demo import demo


def test_loopback_verification() -> None:
    person, business = demo()
    assert person == {
        "kind": "person",
        "attempts": 1,
        "status": "approved",
        "audit": ["created", "dispatch", "approved"],
    }
    assert business == {
        "kind": "business",
        "attempts": 2,
        "status": "approved",
        "audit": [
            "created",
            "dispatch",
            "retry_scheduled",
            "dispatch",
            "review",
            "approved.evidence_confirmed",
        ],
    }


def test_simulator_rejects_unauthorized_dispatch() -> None:
    from secrets import token_hex
    from uuid import uuid4

    from fastapi.testclient import TestClient

    from casewake.simulator import simulator

    key = str(uuid4())
    with TestClient(simulator("http://127.0.0.1", token_hex(), token_hex())) as client:
        reply = client.post(
            "/checks",
            headers={"Idempotency-Key": key},
            json={"case_id": key, "kind": "person", "subject_ref": str(uuid4())},
        )
        assert reply.status_code == 401
