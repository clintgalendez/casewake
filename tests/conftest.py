from collections.abc import Iterator
from pathlib import Path
from secrets import token_hex

import pytest
from fastapi.testclient import TestClient

from casewake.api import create_app
from casewake.config import Settings


@pytest.fixture
def config(tmp_path: Path) -> Settings:
    return Settings(tmp_path / "db.sqlite", token_hex(), token_hex(), token_hex(), token_hex())


@pytest.fixture
def client(config: Settings) -> Iterator[TestClient]:
    with TestClient(create_app(config)) as session:
        yield session
