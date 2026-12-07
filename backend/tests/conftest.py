"""
Shared fixtures for the API test suite.

The API runs in-process through FastAPI's TestClient: no server is started and nothing
listens on a port. Domain tests do not use these fixtures (none of them is autouse).
"""

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.src.api import api


@pytest.fixture
def client() -> Iterator[TestClient]:
    """A TestClient on the API app.

    Unhandled exceptions surface as HTTP 500 responses instead of being raised into the
    test, so the current behaviour of failing endpoints can be pinned.
    """
    with TestClient(api.app, raise_server_exceptions=False) as test_client:
        yield test_client


@pytest.fixture
def upload_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Points the MIDI upload folder at a per-test temporary directory and returns it."""
    folder = tmp_path / "midi"
    folder.mkdir()
    monkeypatch.setattr(api, "MIDI_FILE_UPLOAD_FOLDER", folder)
    return folder
