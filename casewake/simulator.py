"""Synthetic loopback provider. No identity data or external services required."""

from hmac import compare_digest
from time import time
from typing import Annotated
from uuid import UUID, uuid4

import httpx
from fastapi import FastAPI, Header, HTTPException, Response

from casewake.events import Event, signature
from casewake.store import Intake


class Check(Intake):
    case_id: UUID


def simulator(api: str, secret: str, token: str) -> FastAPI:
    app = FastAPI(docs_url=None, redoc_url=None)
    events: dict[UUID, Event] = {}

    @app.post("/checks")
    async def check(
        request: Check,
        idempotency_key: Annotated[UUID, Header()],
        authorization: Annotated[str, Header()] = "",
    ) -> Response:
        if not compare_digest(authorization.encode(), f"Bearer {token}".encode()):
            raise HTTPException(401)
        if request.case_id != idempotency_key:
            raise HTTPException(409)
        if idempotency_key not in events:
            events[idempotency_key] = Event(
                event_id=uuid4(),
                case_id=request.case_id,
                result="review" if request.kind == "business" else "approved",
            )
            if request.kind == "business":
                return Response(status_code=503)

        # Deliberately race the acknowledgement and redeliver the same event.
        body = events[idempotency_key].model_dump_json().encode()
        stamp = str(int(time()))
        headers = {
            "X-Timestamp": stamp,
            "X-Signature": signature(secret, stamp, body),
            "Content-Type": "application/json",
        }
        async with httpx.AsyncClient(base_url=api, trust_env=False) as client:
            for _ in range(2):
                reply = await client.post(
                    "/webhooks/verification", content=body, headers=headers
                )
                if not reply.is_success:
                    return Response(status_code=502)
        return Response(status_code=202)

    return app
