import os
import signal
import subprocess
import sys
from pathlib import Path
from secrets import token_hex
from socket import socket
from time import sleep


def test_double_interrupt_during_shutdown(tmp_path: Path) -> None:
    with socket() as reserve, socket() as api:
        reserve.bind(("127.0.0.1", 0))
        api.bind(("127.0.0.1", 0))
        api_port = api.getsockname()[1]
        port = reserve.getsockname()[1]
    env = {
        **os.environ,
        "CASEWAKE_DB": str(tmp_path / "stop.sqlite"),
        "API_PORT": str(api_port),
        "PROVIDER_PORT": str(port),
        "INTAKE_TOKEN": token_hex(),
        "REVIEWER_TOKEN": token_hex(),
        "AUDITOR_TOKEN": token_hex(),
        "WEBHOOK_SECRET": token_hex(),
        "PROVIDER_TOKEN": token_hex(),
    }
    ready = tmp_path / "stdout"
    with (
        ready.open("w") as output,
        subprocess.Popen(
            [sys.executable, "-m", "casewake.demo", "--serve"],
            env=env,
            stdout=output,
            stderr=subprocess.PIPE,
            text=True,
        ) as process,
    ):
        try:
            for _ in range(100):
                if "listening" in ready.read_text() or process.poll() is not None:
                    break
                sleep(0.05)
            assert "listening" in ready.read_text()
            process.send_signal(signal.SIGINT)
            sleep(0.05)
            process.send_signal(signal.SIGINT)
            _, errors = process.communicate(timeout=8)
            assert process.returncode == 0, errors
            assert "Traceback" not in errors
        finally:
            if process.poll() is None:
                process.kill()
    with socket() as probe:
        probe.bind(("127.0.0.1", port))
    with socket() as probe:
        probe.bind(("127.0.0.1", api_port))
