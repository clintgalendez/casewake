import json
import logging
import sqlite3
from collections.abc import Awaitable, Callable
from hmac import compare_digest
from time import time
from typing import Annotated
from uuid import UUID, uuid4

from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import UUID4, ValidationError
from starlette.concurrency import run_in_threadpool

from casewake.config import Settings
from casewake.events import Event, authentic, receive
from casewake.review import Decision, Entry, history, queue, resolve
from casewake.store import (
    Case,
    Conflict,
    Intake,
    Missing,
    get_case,
    initialize,
    onboard,
    transaction,
)

logger = logging.getLogger("casewake")
bearer = HTTPBearer(auto_error=False)


def create_app(settings: Settings | None = None) -> FastAPI:
    config = settings or Settings.from_env()
    path = config.database
    initialize(path)
    app = FastAPI(title="Casewake", version="1.0.0", docs_url=None, redoc_url=None)

    def require(*allowed: str) -> Callable[..., str]:
        def authorize(
            credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
        ) -> str:
            supplied = credentials.credentials.encode() if credentials else b""
            for role in ("intake", "reviewer", "auditor"):
                if compare_digest(supplied, getattr(config, role).encode()):
                    if role not in allowed:
                        raise HTTPException(403, "Forbidden")
                    return role
            raise HTTPException(401, "Unauthorized", headers={"WWW-Authenticate": "Bearer"})

        return authorize

    @app.middleware("http")
    async def access(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        request_id = str(uuid4())
        try:
            response = await call_next(request)
        except sqlite3.OperationalError:
            response = JSONResponse({"detail": "Storage unavailable"}, 503)
        except Exception:
            response = JSONResponse({"detail": "Internal error"}, 500)
        response.headers["X-Request-ID"] = request_id
        response.headers["Cache-Control"] = "no-store"
        # A route template excludes IDs, query strings and untrusted paths.
        logger.info(
            json.dumps(
                {
                    "request_id": request_id,
                    "route": getattr(request.scope.get("route"), "path", "unmatched"),
                    "status": response.status_code,
                }
            )
        )
        return response

    @app.exception_handler(RequestValidationError)
    async def invalid(_: Request, exc: RequestValidationError) -> JSONResponse:
        return JSONResponse({"detail": "Invalid request"}, 422)

    @app.exception_handler(Conflict)
    async def conflict(_: Request, exc: Conflict) -> JSONResponse:
        return JSONResponse({"detail": "Case conflict"}, 409)

    @app.exception_handler(Missing)
    async def missing(_: Request, exc: Missing) -> JSONResponse:
        return JSONResponse({"detail": "Case not found"}, 404)

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.post(
        "/cases",
        status_code=201,
        dependencies=[Depends(require("intake"))],
        responses={200: {"model": Case, "description": "Replayed intake"}},
    )
    def create(
        intake: Intake, idempotency_key: Annotated[UUID4, Header()], response: Response
    ) -> Case:
        case, created = onboard(path, idempotency_key, intake, int(time()))
        if not created:
            response.status_code = 200
        return case

    @app.get("/cases/{case_id}", dependencies=[Depends(require("intake", "reviewer"))])
    def lookup(case_id: UUID) -> Case:
        with transaction(path, write=False) as db:
            return get_case(db, case_id)

    @app.post("/webhooks/verification")
    async def webhook(request: Request) -> dict[str, str]:
        body = b""
        async for chunk in request.stream():
            if len(body) + len(chunk) > 8192:
                raise HTTPException(413, "Event too large")
            body += chunk
        now = int(time())
        if not authentic(
            config.webhook,
            request.headers.get("X-Timestamp", ""),
            request.headers.get("X-Signature", ""),
            body,
            now,
        ):
            raise HTTPException(401, "Invalid signature")
        try:
            event = Event.model_validate_json(body)
        except ValidationError as exc:
            raise HTTPException(422, "Invalid event") from exc
        return {"delivery": await run_in_threadpool(receive, path, event, now)}

    @app.get("/reviews", dependencies=[Depends(require("reviewer"))])
    def reviews(limit: Annotated[int, Query(ge=1, le=100)] = 25) -> list[Case]:
        return queue(path, limit)

    @app.post("/cases/{case_id}/decision", dependencies=[Depends(require("reviewer"))])
    def decide(case_id: UUID, decision: Decision) -> Case:
        return resolve(path, case_id, decision, int(time()))

    @app.get("/cases/{case_id}/audit", dependencies=[Depends(require("auditor"))])
    def audit(
        case_id: UUID, after: Annotated[int, Query(ge=0, le=2**63 - 1)] = 0
    ) -> list[Entry]:
        return history(path, case_id, after)

    return app
