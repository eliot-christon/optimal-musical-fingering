"""Error contract of the API (ticket T02 of epic api-error-handling).

Every failure answers with a 4xx status and FastAPI's default body `{"detail": <str>}`,
never HTTP 200 with an "error" key and never HTTP 500 for bad user input. Pydantic
validation failures (422) keep FastAPI's list-form detail.

| case                                   | status |
|----------------------------------------|--------|
| unknown instrument (all 4 endpoints)   | 400    |
| malformed or out-of-range note         | 400    |
| empty note list                        | 400    |
| valid notes, no playable position      | 422    |
| MIDI file not found                    | 404    |
| file not parsable as MIDI              | 400    |
| MIDI file with no notes                | 422    |
| midi_frame_rate <= 0                   | 422    |
"""

import shutil
from pathlib import Path
from typing import Any

import pretty_midi
import pytest
from fastapi.testclient import TestClient
from httpx import Response

MIDI_SAMPLES_DIR = Path(__file__).parents[1] / "assets" / "midi_files"
PLAYABLE_SAMPLE = MIDI_SAMPLES_DIR / "test_sample4.mid"
FORMERLY_UNPLAYABLE_SAMPLE = MIDI_SAMPLES_DIR / "test_sample1.mid"

NOTE_ENDPOINTS = ["/getBestPosFromNotes", "/getAllPosFromNotes"]
CHORD_NOTES = ["C4", "E4", "G4"]


def _notes_payload(notes: list[str], instrument: str = "Guitar") -> dict[str, Any]:
    return {"notes": notes, "instrument": instrument}


def _midi_payload(
    file_name: str, instrument: str = "Guitar", frame_rate: int | None = None
) -> dict[str, Any]:
    payload: dict[str, Any] = {"midi_file_name": file_name, "instrument_name": instrument}
    if frame_rate is not None:
        payload["midi_frame_rate"] = frame_rate
    return payload


def _install_sample(upload_dir: Path, sample: Path) -> None:
    shutil.copy(sample, upload_dir / sample.name)


def _assert_detail(response: Response, status: int, must_contain: str | None = None) -> str:
    """Checks the status and the `{"detail": <non-empty str>}` body; returns the detail."""
    assert response.status_code == status
    body = response.json()
    assert "error" not in body
    assert set(body) == {"detail"}
    detail = body["detail"]
    assert isinstance(detail, str)
    assert detail.strip()
    if must_contain is not None:
        assert must_contain in detail
    return detail


# Instrument errors


def test_instrument_details_unknown_instrument(client: TestClient) -> None:
    """GET /getInstrumentDetails with an unknown instrument is a 400 naming it."""
    response = client.get("/getInstrumentDetails", params={"instrument_name": "Kazoo"})
    _assert_detail(response, 400, "Kazoo")


@pytest.mark.parametrize("endpoint", NOTE_ENDPOINTS)
def test_notes_unknown_instrument(client: TestClient, endpoint: str) -> None:
    """The note endpoints answer 400 with the instrument name in the detail."""
    response = client.post(endpoint, json=_notes_payload(["C4"], "Kazoo"))
    _assert_detail(response, 400, "Kazoo")


@pytest.mark.parametrize("endpoint", NOTE_ENDPOINTS)
def test_notes_unknown_instrument_with_malformed_note(client: TestClient, endpoint: str) -> None:
    """Whichever check runs first, the answer is a clean 400 (never a 500)."""
    response = client.post(endpoint, json=_notes_payload(["H4"], "Kazoo"))
    assert response.status_code == 400
    assert isinstance(response.json()["detail"], str)


def test_midi_unknown_instrument(client: TestClient, upload_dir: Path) -> None:
    """POST /midi2optimalPositions with an existing file and an unknown instrument is a 400."""
    _install_sample(upload_dir, PLAYABLE_SAMPLE)
    response = client.post(
        "/midi2optimalPositions", json=_midi_payload(PLAYABLE_SAMPLE.name, "Kazoo")
    )
    _assert_detail(response, 400, "Kazoo")


# Note errors


@pytest.mark.parametrize("endpoint", NOTE_ENDPOINTS)
@pytest.mark.parametrize(
    ("notes", "offending"),
    [
        pytest.param(["C4", "H4"], "'H4'", id="unknown-letter"),
        pytest.param(["C"], "'C'", id="missing-octave"),
        pytest.param(["c4"], "'c4'", id="lowercase"),
        pytest.param(["C#"], "'C#'", id="accidental-without-octave"),
        pytest.param(["C10"], "'C10'", id="out-of-midi-range"),
    ],
)
def test_malformed_or_out_of_range_note(
    client: TestClient, endpoint: str, notes: list[str], offending: str
) -> None:
    """A malformed or out-of-range note is a 400 and the detail names it."""
    response = client.post(endpoint, json=_notes_payload(notes))
    assert response.status_code != 500
    _assert_detail(response, 400, offending)


@pytest.mark.parametrize("endpoint", NOTE_ENDPOINTS)
def test_empty_note_list(client: TestClient, endpoint: str) -> None:
    """An empty note list is a 400."""
    response = client.post(endpoint, json=_notes_payload([]))
    _assert_detail(response, 400)


# Valid notes but no playable position


@pytest.mark.parametrize("endpoint", NOTE_ENDPOINTS)
def test_no_playable_position(client: TestClient, endpoint: str) -> None:
    """C0 is below the guitar's range: well-formed but unplayable, so 422."""
    response = client.post(endpoint, json=_notes_payload(["C0"]))
    _assert_detail(response, 422)


# MIDI endpoint errors


@pytest.mark.usefixtures("upload_dir")
def test_midi_file_not_found(client: TestClient) -> None:
    """A file absent from the upload folder is a 404 naming the file."""
    response = client.post("/midi2optimalPositions", json=_midi_payload("missing.mid"))
    _assert_detail(response, 404, "missing.mid")


@pytest.mark.usefixtures("upload_dir")
def test_midi_file_checked_before_instrument(client: TestClient) -> None:
    """With both a missing file and an unknown instrument, the missing file wins."""
    response = client.post("/midi2optimalPositions", json=_midi_payload("missing.mid", "Kazoo"))
    _assert_detail(response, 404, "missing.mid")


@pytest.mark.parametrize(
    ("file_name", "content"),
    [
        pytest.param("bad.mid", b"not a midi file", id="garbage"),
        pytest.param("empty.mid", b"", id="empty"),
    ],
)
def test_midi_file_not_parsable(
    client: TestClient, upload_dir: Path, file_name: str, content: bytes
) -> None:
    """A stored file that is not a MIDI file is a 400, not a 500."""
    (upload_dir / file_name).write_bytes(content)
    response = client.post("/midi2optimalPositions", json=_midi_payload(file_name))
    assert response.status_code != 500
    _assert_detail(response, 400)


def test_midi_formerly_unplayable_piece_is_reduced(client: TestClient, upload_dir: Path) -> None:
    """sample1 on Guitar used to be a 422 (graph errors); since T05 it is reduced and gets 200."""
    _install_sample(upload_dir, FORMERLY_UNPLAYABLE_SAMPLE)
    response = client.post(
        "/midi2optimalPositions", json=_midi_payload(FORMERLY_UNPLAYABLE_SAMPLE.name)
    )
    assert response.status_code == 200
    body = response.json()
    assert "error" not in body
    assert len(body) > 0


def test_midi_no_notes_file_is_422(client: TestClient, upload_dir: Path) -> None:
    """A valid MIDI file with no notes is still a 422 with a string detail."""
    pretty_midi.PrettyMIDI().write(str(upload_dir / "silent.mid"))
    response = client.post("/midi2optimalPositions", json=_midi_payload("silent.mid"))
    _assert_detail(response, 422)


@pytest.mark.parametrize("frame_rate", [0, -5])
def test_midi_frame_rate_must_be_positive(
    client: TestClient, upload_dir: Path, frame_rate: int
) -> None:
    """midi_frame_rate <= 0 is rejected by pydantic (422, list-form detail)."""
    _install_sample(upload_dir, PLAYABLE_SAMPLE)
    response = client.post(
        "/midi2optimalPositions",
        json=_midi_payload(PLAYABLE_SAMPLE.name, frame_rate=frame_rate),
    )
    assert response.status_code == 422
    assert "error" not in response.json()
    assert response.json()["detail"]


# Success shapes are unchanged


def test_regression_instrument_details(client: TestClient) -> None:
    """GET /getInstrumentDetails still returns its four keys."""
    response = client.get("/getInstrumentDetails", params={"instrument_name": "Guitar"})
    assert response.status_code == 200
    body = response.json()
    assert {"strings", "frets", "range", "description"} <= set(body)
    assert "error" not in body


def test_regression_best_pos(client: TestClient) -> None:
    """POST /getBestPosFromNotes still returns strings, frets and fingers of equal length."""
    response = client.post("/getBestPosFromNotes", json=_notes_payload(CHORD_NOTES))
    assert response.status_code == 200
    body = response.json()
    assert "error" not in body
    assert len(body["strings"]) == len(body["frets"]) == len(body["fingers"])
    assert len(body["strings"]) > 0


def test_regression_all_pos(client: TestClient) -> None:
    """POST /getAllPosFromNotes still returns a non-empty dict of [position, cost] pairs."""
    response = client.post("/getAllPosFromNotes", json=_notes_payload(CHORD_NOTES))
    assert response.status_code == 200
    body = response.json()
    assert body
    assert "error" not in body
    for value in body.values():
        position, cost = value
        assert {"strings", "frets", "fingers"} <= set(position)
        assert isinstance(cost, int | float)


def test_regression_midi_positions(client: TestClient, upload_dir: Path) -> None:
    """POST /midi2optimalPositions with sample4 on Guitar still returns a non-empty dict."""
    _install_sample(upload_dir, PLAYABLE_SAMPLE)
    response = client.post("/midi2optimalPositions", json=_midi_payload(PLAYABLE_SAMPLE.name))
    assert response.status_code == 200
    body = response.json()
    assert body
    assert "error" not in body
