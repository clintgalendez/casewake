import hashlib
import hmac
from time import time
from uuid import uuid4

import httpx
from fastapi.testclient import TestClient

from casewake.config import Settings
from casewake.events import Event
from casewake.store import Intake, get_case, onboard, transaction
from casewake.worker import tick


def signed(config: Settings, raw: bytes, offset: int = 0) -> dict[str, str]:
    stamp = str(int(time()) + offset)
    mac = hmac.new(config.webhook.encode(), stamp.encode() + b"." + raw, hashlib.sha256)
    return {"X-Timestamp": stamp, "X-Signature": mac.hexdigest()}


URL = "/webhooks/verification"


def test_signature_precedes_validation(client: TestClient, config: Settings) -> None:
    raw = b"{}"
    assert client.post(URL, content=raw).status_code == 401
    assert client.post(URL, content=raw + b" ", headers=signed(config, raw)).status_code == 401
    for offset in (-3600, 3600):
        assert (
            client.post(URL, content=raw, headers=signed(config, raw, offset)).status_code
            == 401
        )
    assert client.post(URL, content=raw, headers=signed(config, raw)).status_code == 422
    assert client.post(URL, content=b"x" * 8193).status_code == 413


def test_callback_beats_acknowledgement(client: TestClient, config: Settings) -> None:
    case, _ = onboard(config.database, uuid4(), Intake(kind="person", subject_ref=uuid4()), 0)
    event = Event(event_id=uuid4(), case_id=case.id, result="approved")
    body = event.model_dump_json().encode()
    assert client.post(URL, content=body, headers=signed(config, body)).status_code == 409

    def provider(_: httpx.Request) -> httpx.Response:
        reply = client.post(URL, content=body, headers=signed(config, body))
        assert reply.json() == {"delivery": "applied"}
        return httpx.Response(202)

    with httpx.Client(base_url="https://test", transport=httpx.MockTransport(provider)) as http:
        tick(config.database, http)
    replay = client.post(URL, content=body, headers=signed(config, body))
    assert replay.json() == {"delivery": "duplicate"}
    event.result = "declined"
    changed = event.model_dump_json().encode()
    assert client.post(URL, content=changed, headers=signed(config, changed)).status_code == 409
    event.event_id = uuid4()
    late = event.model_dump_json().encode()
    assert client.post(URL, content=late, headers=signed(config, late)).json() == {
        "delivery": "ignored"
    }
    with transaction(config.database) as db:
        assert get_case(db, case.id).status == "approved"
        actions = db.execute("SELECT action FROM audit ORDER BY sequence")
        assert [row[0] for row in actions] == [
            "created",
            "dispatch",
            "approved",
            "late_result_ignored",
        ]
