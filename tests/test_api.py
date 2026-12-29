import json
import logging
from dataclasses import replace
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from casewake.config import Settings


def test_health(client: TestClient) -> None:
    assert client.get("/health").json() == {"status": "ok"}


def test_credentials_are_isolated(config: Settings) -> None:
    with pytest.raises(ValueError):
        replace(config, intake=config.reviewer)


def test_intake_replay_and_permissions(client: TestClient, config: Settings) -> None:
    data = {"subject_ref": str(uuid4()), "kind": "person"}
    client.headers["Idempotency-Key"] = str(uuid4())
    assert client.post("/cases", json=data).status_code == 401
    client.headers["Authorization"] = f"Bearer {config.reviewer}"
    assert client.post("/cases", json=data).status_code == 403
    client.headers["Authorization"] = f"Bearer {config.intake}"
    first = client.post("/cases", json=data)
    assert first.status_code == 201
    replay = client.post("/cases", json=data)
    assert replay.status_code == 200
    assert replay.json() == first.json()
    data["kind"] = "business"
    assert client.post("/cases", json=data).status_code == 409
    url = "/cases/" + first.json()["id"]
    assert client.get(url).json() == first.json()
    assert client.get(f"/cases/{uuid4()}").status_code == 404
    client.headers["Authorization"] = f"Bearer {config.auditor}"
    assert client.get(url).status_code == 403


def test_rejected_data_stays_private(
    client: TestClient, config: Settings, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO, logger="casewake")
    client.headers["Authorization"] = f"Bearer {config.intake}"
    client.headers["Idempotency-Key"] = str(uuid4())
    data = {"subject_ref": str(uuid4()), "kind": "person", "name": "sensitive"}
    result = client.post("/cases?debug=sensitive", json=data)
    assert result.status_code == 422
    assert result.headers["cache-control"] == "no-store"
    assert json.loads(caplog.records[0].message)["request_id"] == result.headers["x-request-id"]
    for value in ("sensitive", config.intake, data["subject_ref"]):
        assert value not in result.text + caplog.text
