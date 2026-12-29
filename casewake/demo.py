"""Start an isolated HTTP exercise or keep a local development stack running."""

import argparse
import json
import logging
import os
import signal
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from secrets import token_hex
from socket import socket
from tempfile import TemporaryDirectory
from threading import Thread
from time import monotonic, sleep
from types import FrameType
from uuid import uuid4

import httpx
import uvicorn
from fastapi import FastAPI

from casewake.api import create_app
from casewake.config import Settings
from casewake.simulator import simulator
from casewake.worker import run, tick


@contextmanager
def serve(app: FastAPI, port: int = 0) -> Iterator[str]:
    with socket() as sock:
        sock.bind(("127.0.0.1", port))
        server = uvicorn.Server(uvicorn.Config(app, access_log=False, log_level="warning"))
        thread = Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        thread.start()
        try:
            deadline = monotonic() + 5
            while not server.started:
                if not thread.is_alive() or monotonic() > deadline:
                    raise RuntimeError("Local HTTP server failed to start")
                sleep(0.01)
            yield f"http://127.0.0.1:{sock.getsockname()[1]}"
        finally:
            server.should_exit = True
            thread.join(timeout=5)


def exercise(
    config: Settings, api: httpx.Client, provider: httpx.Client
) -> list[dict[str, object]]:
    results = []
    for kind in ("person", "business"):
        api.headers["Authorization"] = f"Bearer {config.intake}"
        case = (
            api.post(
                "/cases",
                headers={"Idempotency-Key": str(uuid4())},
                json={"kind": kind, "subject_ref": str(uuid4())},
            )
            .raise_for_status()
            .json()
        )
        url = f"/cases/{case['id']}"
        deadline = monotonic() + 10
        while case["status"] == "queued":
            if monotonic() > deadline:
                raise RuntimeError("Timed out waiting for dispatch")
            if not tick(config.database, provider):
                sleep(0.1)
                continue
            case = api.get(url).raise_for_status().json()
        if case["status"] == "review":
            api.headers["Authorization"] = f"Bearer {config.reviewer}"
            case = (
                api.post(url + "/decision", json={"reason": "evidence_confirmed"})
                .raise_for_status()
                .json()
            )
        api.headers["Authorization"] = f"Bearer {config.auditor}"
        history = api.get(url + "/audit").raise_for_status().json()
        if case["status"] != "approved":
            raise RuntimeError("Unexpected synthetic outcome")
        results.append(
            {
                "kind": kind,
                "status": case["status"],
                "attempts": case["attempts"],
                "audit": [entry["action"] for entry in history],
            }
        )
    return results


def demo() -> list[dict[str, object]]:
    with TemporaryDirectory() as tmp:
        config = Settings(
            Path(tmp) / "demo.sqlite", token_hex(), token_hex(), token_hex(), token_hex()
        )
        with (
            serve(create_app(config)) as api_url,
            serve(simulator(api_url, config.webhook, config.provider_token)) as provider_url,
            httpx.Client(base_url=api_url, trust_env=False) as api,
            httpx.Client(
                base_url=provider_url,
                trust_env=False,
                headers={"Authorization": f"Bearer {config.provider_token}"},
            ) as provider,
        ):
            return exercise(config, api, provider)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--serve", action="store_true", help="run with environment credentials")
    if not parser.parse_args().serve:
        for result in demo():
            print(json.dumps(result))
        return
    logging.basicConfig(format="%(message)s")
    logging.getLogger("casewake").setLevel(logging.INFO)
    config = Settings.from_env()
    stopping = False

    def stop(signum: int, frame: FrameType | None) -> None:
        # A terminal interrupt can also be forwarded by the process launcher.
        nonlocal stopping
        stopping = True

    signal.signal(signal.SIGINT, stop)
    signal.signal(signal.SIGTERM, stop)
    with (
        serve(create_app(config), int(os.getenv("API_PORT", "8100"))) as url,
        serve(simulator(url, config.webhook, config.provider_token), config.provider_port),
    ):
        print(f"Casewake listening at {url}", flush=True)
        run(config, lambda: stopping)


if __name__ == "__main__":
    main()
