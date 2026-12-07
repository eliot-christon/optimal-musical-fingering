"""
This is the test suite for the API endpoints of the musical instrument fingering application.
It runs the API in-process with FastAPI's TestClient (see conftest.py): no server needed.
"""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.src.api import api

REPO_UPLOADS = Path(__file__).resolve().parents[2] / ".uploads"

C_MAJOR_ON_GUITAR = {"notes": ["C4", "E4", "G4"], "instrument": "Guitar"}
MALFORMED_NOTE_ON_GUITAR = {"notes": ["X4"], "instrument": "Guitar"}


def test_get_best_pos_from_notes(client: TestClient) -> None:
    """Test the retrieval of the best position from musical notes."""
    response = client.post("/getBestPosFromNotes", json=C_MAJOR_ON_GUITAR)
    assert response.status_code == 200
    body = response.json()
    assert "strings" in body
    assert "frets" in body
    assert "fingers" in body
    assert len(body["strings"]) == len(body["frets"])
    assert len(body["strings"]) == len(body["fingers"])


def test_get_instrument_details(client: TestClient) -> None:
    """Test the retrieval of instrument details."""
    response = client.get("/getInstrumentDetails", params={"instrument_name": "Guitar"})
    assert response.status_code == 200
    body = response.json()
    assert "strings" in body
    assert "frets" in body
    assert "range" in body
    assert "description" in body
    assert body["range"][0] < body["range"][1]
    assert isinstance(body["description"], str)
    assert isinstance(body["frets"], int)


def test_root_serves_html(client: TestClient) -> None:
    """The root endpoint answers with an HTML page."""
    response = client.get("/")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/html")


def test_upload_dir_fixture_is_isolated(upload_dir: Path) -> None:
    """The upload_dir fixture redirects uploads away from the repository's .uploads folder."""
    assert upload_dir == api.MIDI_FILE_UPLOAD_FOLDER
    assert upload_dir.is_dir()
    assert not upload_dir.resolve().is_relative_to(REPO_UPLOADS)


def test_malformed_note_is_a_client_error(client: TestClient) -> None:
    """A malformed note is reported as a 400 with a detail message, not a 500."""
    response = client.post("/getBestPosFromNotes", json=MALFORMED_NOTE_ON_GUITAR)
    assert response.status_code == 400
    assert "X4" in response.json()["detail"]


def test_unhandled_exception_surfaces_as_500(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """An unexpected exception in a domain function still gives a 500, not a 4xx."""

    def explode(*_args: object, **_kwargs: object) -> None:
        message = "boom"
        raise RuntimeError(message)

    # Patched where the endpoint looks the function up, to simulate a bug in the domain layer.
    monkeypatch.setattr(api, "get_best_pos_from_notes", explode)
    response = client.post("/getBestPosFromNotes", json=C_MAJOR_ON_GUITAR)
    assert response.status_code == 500
