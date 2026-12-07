"""Characterisation tests for the instrument and note endpoints of the API.

Errors follow the contract of epic `api-error-handling` T02: 4xx with a `{"detail": str}`
body (see test_api_errors.py for the full table).
"""

import json
from typing import Any

import pytest
from fastapi.testclient import TestClient

from backend.src.api.api import INSTRUMENT_CLASSES
from backend.src.api.get_all_pos_from_notes import get_all_pos_from_notes
from backend.src.api.get_best_pos_from_notes import get_best_pos_from_notes
from backend.src.instruments.neck_instrument import Guitar

CHORD_NOTES = ["C4", "E4", "G4"]
CHORD_MIDI = [60, 64, 67]
POSITION_KEYS = {"strings", "frets", "fingers", "id"}

MALFORMED_NOTES = ["X4", "c4", "C", "C#", "C99"]


def _normalise(data: dict[str, Any]) -> dict[str, Any]:
    """Round-trips data through JSON, as the HTTP layer does."""
    return json.loads(json.dumps(data))


def _payload(notes: list[str], instrument: str = "Guitar") -> dict[str, Any]:
    return {"notes": notes, "instrument": instrument}


@pytest.mark.parametrize("name", list(INSTRUMENT_CLASSES))
def test_instrument_details_each_known_instrument(client: TestClient, name: str) -> None:
    """Each known instrument returns its own detail() payload."""
    response = client.get("/getInstrumentDetails", params={"instrument_name": name})
    assert response.status_code == 200
    expected = _normalise(INSTRUMENT_CLASSES[name]().detail())
    assert response.json() == expected
    assert set(expected) == {"strings", "frets", "range", "description"}


def test_instrument_details_unknown_instrument(client: TestClient) -> None:
    """An unknown instrument is a 400 whose detail names it."""
    response = client.get("/getInstrumentDetails", params={"instrument_name": "Piano"})
    assert response.status_code == 400
    assert "Piano" in response.json()["detail"]


def test_instrument_details_name_is_case_sensitive(client: TestClient) -> None:
    """A wrongly cased instrument name is unknown: 400."""
    response = client.get("/getInstrumentDetails", params={"instrument_name": "guitar"})
    assert response.status_code == 400
    assert "guitar" in response.json()["detail"]


def test_instrument_details_missing_param(client: TestClient) -> None:
    """A missing query parameter is rejected by FastAPI validation."""
    response = client.get("/getInstrumentDetails")
    assert response.status_code == 422


def test_best_pos_matches_domain(client: TestClient) -> None:
    """The best position equals the domain result, serialised."""
    response = client.post("/getBestPosFromNotes", json=_payload(CHORD_NOTES))
    assert response.status_code == 200
    body = response.json()
    expected = get_best_pos_from_notes(CHORD_MIDI, Guitar())
    assert not isinstance(expected, int)
    assert body == _normalise(expected.to_json())
    assert set(body) == POSITION_KEYS
    assert len(body["strings"]) == 3


def test_best_pos_unknown_instrument(client: TestClient) -> None:
    """An unknown instrument is a 400 whose detail names it."""
    response = client.post("/getBestPosFromNotes", json=_payload(CHORD_NOTES, "Piano"))
    assert response.status_code == 400
    assert "Piano" in response.json()["detail"]


def test_best_pos_unplayable_note(client: TestClient) -> None:
    """A well-formed note below the instrument's range is a 422 with a message."""
    response = client.post("/getBestPosFromNotes", json=_payload(["C1"]))
    assert response.status_code == 422
    assert isinstance(response.json()["detail"], str)
    assert response.json()["detail"]


def test_best_pos_empty_notes(client: TestClient) -> None:
    """An empty note list is a 400."""
    response = client.post("/getBestPosFromNotes", json=_payload([]))
    assert response.status_code == 400
    assert response.json()["detail"]


@pytest.mark.parametrize("note", MALFORMED_NOTES)
def test_best_pos_malformed_note(client: TestClient, note: str) -> None:
    """A malformed note is a 400 whose detail names it."""
    response = client.post("/getBestPosFromNotes", json=_payload([note]))
    assert response.status_code == 400
    assert f"'{note}'" in response.json()["detail"]


def test_best_pos_missing_field(client: TestClient) -> None:
    """A body without the instrument field is rejected with 422."""
    response = client.post("/getBestPosFromNotes", json={"notes": ["C4"]})
    assert response.status_code == 422


def test_all_pos_matches_domain(client: TestClient) -> None:
    """All positions are indexed contiguously as [position, cost] pairs."""
    response = client.post("/getAllPosFromNotes", json=_payload(CHORD_NOTES))
    assert response.status_code == 200
    body = response.json()
    domain = get_all_pos_from_notes(CHORD_MIDI, Guitar())
    assert not isinstance(domain, int)
    count = len(domain)
    assert count > 0
    assert list(body) == [str(i) for i in range(count)]
    for position_json, cost in body.values():
        assert set(position_json) == POSITION_KEYS
        assert isinstance(cost, int | float)


def test_best_pos_is_among_all_pos(client: TestClient) -> None:
    """The best position is one of the positions listed by the all endpoint."""
    best = client.post("/getBestPosFromNotes", json=_payload(CHORD_NOTES)).json()
    everything = client.post("/getAllPosFromNotes", json=_payload(CHORD_NOTES)).json()
    assert best in [position_json for position_json, _ in everything.values()]


def test_all_pos_unknown_instrument(client: TestClient) -> None:
    """An unknown instrument is a 400 whose detail names it."""
    response = client.post("/getAllPosFromNotes", json=_payload(CHORD_NOTES, "Piano"))
    assert response.status_code == 400
    assert "Piano" in response.json()["detail"]


def test_all_pos_unplayable_note(client: TestClient) -> None:
    """A well-formed note below the instrument's range is a 422 with a message."""
    response = client.post("/getAllPosFromNotes", json=_payload(["C1"]))
    assert response.status_code == 422
    assert isinstance(response.json()["detail"], str)
    assert response.json()["detail"]


def test_all_pos_malformed_note(client: TestClient) -> None:
    """A malformed note is a 400 whose detail names it."""
    response = client.post("/getAllPosFromNotes", json=_payload(["X4"]))
    assert response.status_code == 400
    assert "'X4'" in response.json()["detail"]


def test_instrument_details_mandolin_has_four_courses(client: TestClient) -> None:
    """Mandolin is exposed as 4 strings, one per course, highest first."""
    response = client.get("/getInstrumentDetails", params={"instrument_name": "Mandolin"})
    assert response.status_code == 200
    assert response.json()["strings"] == ["E5", "A4", "D4", "G3"]
