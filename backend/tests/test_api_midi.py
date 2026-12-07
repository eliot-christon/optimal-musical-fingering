"""
Characterisation tests for the MIDI endpoints (/upload and /midi2optimalPositions).

They pin the current behaviour, errors included, against an isolated upload folder.
Name confinement and the size cap are covered in test_api_upload.py.
"""

import json
import shutil
from pathlib import Path

import pretty_midi
import pytest
from fastapi.testclient import TestClient

from backend.src.api.midi2optimal_positions import midi2optimal_positions
from backend.src.instruments.neck_instrument import Guitar
from backend.src.music_piece.arrangement.playable_reduction import (
    ChordAdjustment,
    reduce_to_playable,
)
from backend.src.music_piece.music_piece import MusicPiece
from backend.src.utils.num2note import num2note

MIDI_SAMPLES_DIR = Path(__file__).parents[1] / "assets" / "midi_files"
PLAYABLE_SAMPLE = MIDI_SAMPLES_DIR / "test_sample4.mid"
FORMERLY_UNPLAYABLE_SAMPLE = MIDI_SAMPLES_DIR / "test_sample1.mid"
REPO_UPLOAD_DIR = Path(__file__).parents[2] / ".uploads" / "midi"


def _install_sample(upload_dir: Path, sample: Path) -> None:
    shutil.copy(sample, upload_dir / sample.name)


# POST /upload


def test_upload_mid_file_saved(client: TestClient, upload_dir: Path) -> None:
    """A .mid upload is saved byte-identical under the upload folder."""
    content = PLAYABLE_SAMPLE.read_bytes()
    response = client.post("/upload", files={"file": ("song.mid", content, "audio/midi")})
    assert response.status_code == 200
    assert response.json() == {"info": "file 'song.mid' saved"}
    assert (upload_dir / "song.mid").read_bytes() == content


def test_upload_does_not_touch_repo_uploads(client: TestClient, upload_dir: Path) -> None:
    """The upload lands in the isolated folder, not in the repo uploads folder."""
    name = "isolation_check_song.mid"
    existed_before = (REPO_UPLOAD_DIR / name).exists()
    response = client.post("/upload", files={"file": (name, b"data", "audio/midi")})
    assert response.status_code == 200
    assert (upload_dir / name).exists()
    assert (REPO_UPLOAD_DIR / name).exists() == existed_before


def test_upload_overwrites_same_name(client: TestClient, upload_dir: Path) -> None:
    """Uploading the same name twice keeps the latest content."""
    first = client.post("/upload", files={"file": ("song.mid", b"content A", "audio/midi")})
    second = client.post("/upload", files={"file": ("song.mid", b"content B", "audio/midi")})
    assert first.status_code == 200
    assert second.status_code == 200
    assert (upload_dir / "song.mid").read_bytes() == b"content B"


def test_upload_wrong_extension(client: TestClient, upload_dir: Path) -> None:
    """A non-MIDI extension is a 400 with a detail message and nothing is saved.

    Name validation in depth (case-insensitivity, traversal) is in test_api_upload.py.
    """
    response = client.post("/upload", files={"file": ("song.txt", b"data", "text/plain")})
    assert response.status_code == 400
    assert response.json()["detail"].strip()
    assert not list(upload_dir.iterdir())


def test_upload_missing_file_field(client: TestClient, upload_dir: Path) -> None:
    """A multipart request without a file part is rejected with 422."""
    response = client.post("/upload", files={"other": ("song.mid", b"data", "audio/midi")})
    assert response.status_code == 422
    assert not list(upload_dir.iterdir())


# POST /midi2optimalPositions


def test_midi_positions_matches_domain(client: TestClient, upload_dir: Path) -> None:
    """The endpoint returns the domain positions, keyed by index."""
    _install_sample(upload_dir, PLAYABLE_SAMPLE)
    expected = midi2optimal_positions(PLAYABLE_SAMPLE, Guitar(), midi_frame_rate=20)

    response = client.post(
        "/midi2optimalPositions",
        json={"midi_file_name": PLAYABLE_SAMPLE.name, "instrument_name": "Guitar"},
    )

    assert response.status_code == 200
    body = response.json()
    assert list(body) == [str(i) for i in range(len(expected))]
    for index, position in enumerate(expected):
        assert body[str(index)] == json.loads(json.dumps(position.to_json()))


def test_midi_positions_default_frame_rate_is_20(client: TestClient, upload_dir: Path) -> None:
    """Omitting midi_frame_rate is the same as sending 20."""
    _install_sample(upload_dir, PLAYABLE_SAMPLE)
    payload = {"midi_file_name": PLAYABLE_SAMPLE.name, "instrument_name": "Guitar"}

    default = client.post("/midi2optimalPositions", json=payload)
    explicit = client.post("/midi2optimalPositions", json={**payload, "midi_frame_rate": 20})

    assert default.status_code == 200
    assert explicit.status_code == 200
    assert default.json() == explicit.json()


@pytest.mark.usefixtures("upload_dir")
def test_midi_positions_file_not_found(client: TestClient) -> None:
    """A file absent from the upload folder is a 404 naming the file."""
    response = client.post(
        "/midi2optimalPositions",
        json={"midi_file_name": "missing.mid", "instrument_name": "Guitar"},
    )
    assert response.status_code == 404
    assert "missing.mid" in response.json()["detail"]


def test_midi_positions_unknown_instrument(client: TestClient, upload_dir: Path) -> None:
    """An unknown instrument is a 400 whose detail names it."""
    _install_sample(upload_dir, PLAYABLE_SAMPLE)
    response = client.post(
        "/midi2optimalPositions",
        json={"midi_file_name": PLAYABLE_SAMPLE.name, "instrument_name": "Piano"},
    )
    assert response.status_code == 400
    assert "Piano" in response.json()["detail"]


@pytest.mark.usefixtures("upload_dir")
def test_midi_positions_file_checked_before_instrument(client: TestClient) -> None:
    """With a missing file and an unknown instrument, the missing file is reported (404)."""
    response = client.post(
        "/midi2optimalPositions",
        json={"midi_file_name": "missing.mid", "instrument_name": "Piano"},
    )
    assert response.status_code == 404
    assert "missing.mid" in response.json()["detail"]


def test_midi_positions_formerly_unplayable_piece_is_reduced(
    client: TestClient, upload_dir: Path
) -> None:
    """sample1 on Guitar used to be a 422; since T05 unplayable chords are reduced (200)."""
    _install_sample(upload_dir, FORMERLY_UNPLAYABLE_SAMPLE)
    response = client.post(
        "/midi2optimalPositions",
        json={"midi_file_name": FORMERLY_UNPLAYABLE_SAMPLE.name, "instrument_name": "Guitar"},
    )
    assert response.status_code == 200
    body = response.json()
    assert len(body) > 0
    assert list(body) == [str(i) for i in range(len(body))]
    for value in body.values():
        assert {"strings", "frets", "fingers", "id"} <= set(value)


def test_midi_positions_sample1_on_ukulele(client: TestClient, upload_dir: Path) -> None:
    """sample1 on Ukulele (many out-of-range notes) is a 200 with the usual success shape."""
    _install_sample(upload_dir, FORMERLY_UNPLAYABLE_SAMPLE)
    response = client.post(
        "/midi2optimalPositions",
        json={"midi_file_name": FORMERLY_UNPLAYABLE_SAMPLE.name, "instrument_name": "Ukulele"},
    )
    assert response.status_code == 200
    body = response.json()
    assert len(body) > 0
    assert list(body) == [str(i) for i in range(len(body))]
    for value in body.values():
        assert {"strings", "frets", "fingers", "id"} <= set(value)


def test_midi_positions_success_shape(client: TestClient, upload_dir: Path) -> None:
    """Keys are "0".."n-1" and every value has strings, frets, fingers and id."""
    _install_sample(upload_dir, PLAYABLE_SAMPLE)
    response = client.post(
        "/midi2optimalPositions",
        json={"midi_file_name": PLAYABLE_SAMPLE.name, "instrument_name": "Guitar"},
    )
    assert response.status_code == 200
    body = response.json()
    assert len(body) > 0
    assert list(body) == [str(i) for i in range(len(body))]
    for value in body.values():
        assert {"strings", "frets", "fingers", "id"} <= set(value)


def test_midi_positions_no_notes_file(client: TestClient, upload_dir: Path, tmp_path: Path) -> None:
    """A MIDI file without notes, uploaded through /upload, is a 422 mentioning no notes."""
    empty = tmp_path / "empty_source.mid"
    pretty_midi.PrettyMIDI().write(str(empty))
    upload = client.post("/upload", files={"file": ("empty.mid", empty.read_bytes(), "audio/midi")})
    assert upload.status_code == 200
    assert (upload_dir / "empty.mid").exists()

    response = client.post(
        "/midi2optimalPositions",
        json={"midi_file_name": "empty.mid", "instrument_name": "Guitar"},
    )
    assert response.status_code == 422
    assert "no notes" in response.json()["detail"].lower()


def test_midi_positions_zero_frame_rate(client: TestClient, upload_dir: Path) -> None:
    """A frame rate of 0 is rejected by pydantic validation (422)."""
    _install_sample(upload_dir, PLAYABLE_SAMPLE)
    response = client.post(
        "/midi2optimalPositions",
        json={
            "midi_file_name": PLAYABLE_SAMPLE.name,
            "instrument_name": "Guitar",
            "midi_frame_rate": 0,
        },
    )
    assert response.status_code == 422


@pytest.mark.usefixtures("upload_dir")
def test_midi_positions_missing_field(client: TestClient) -> None:
    """A body without instrument_name is rejected with 422."""
    response = client.post("/midi2optimalPositions", json={"midi_file_name": PLAYABLE_SAMPLE.name})
    assert response.status_code == 422


# Adjustment report

FOLD_AND_DROP_CHORD = (37, 44, 51, 56, 63)
FOLD_AND_DROP_EXPECTED = {
    "original": ["C#2", "G#2", "D#3", "G#3", "D#4"],
    "played": ["C#3", "D#3", "G#3", "D#4"],
    "folded": [{"from": "C#2", "to": "C#3"}],
    "dropped": ["G#2"],
}
SINGLE_FOLD_EXPECTED = {
    "original": ["F#1"],
    "played": ["F#2"],
    "folded": [{"from": "F#1", "to": "F#2"}],
    "dropped": [],
}
BASE_KEYS = {"strings", "frets", "fingers", "id"}


def _write_chord_midi(path: Path, pitches: tuple[int, ...]) -> Path:
    """Writes a one-instrument MIDI file whose notes all sound from 0.0 to 1.0 s."""
    midi = pretty_midi.PrettyMIDI()
    instrument = pretty_midi.Instrument(program=0)
    for pitch in pitches:
        instrument.notes.append(pretty_midi.Note(velocity=100, pitch=pitch, start=0.0, end=1.0))
    midi.instruments.append(instrument)
    midi.write(str(path))
    return path


def _post_positions(client: TestClient, file_name: str, **extra: int) -> dict:
    """Posts to /midi2optimalPositions with Guitar, asserts a 200 and returns the body."""
    response = client.post(
        "/midi2optimalPositions",
        json={"midi_file_name": file_name, "instrument_name": "Guitar", **extra},
    )
    assert response.status_code == 200
    return response.json()


def _adjustment_to_json(adjustment: ChordAdjustment) -> dict:
    """The domain adjustment expressed with note names, as the endpoint must report it."""
    return {
        "original": [num2note(n) for n in adjustment.original],
        "played": [num2note(n) for n in adjustment.played],
        "folded": [{"from": num2note(a), "to": num2note(b)} for a, b in adjustment.folded],
        "dropped": [num2note(n) for n in adjustment.dropped],
    }


def _domain_adjustments(frame_rate: int) -> list[ChordAdjustment]:
    piece = MusicPiece.from_midi(FORMERLY_UNPLAYABLE_SAMPLE, fs=frame_rate)
    return reduce_to_playable(piece, Guitar())[1]


@pytest.mark.parametrize(
    ("pitches", "expected"),
    [(FOLD_AND_DROP_CHORD, FOLD_AND_DROP_EXPECTED), ((30,), SINGLE_FOLD_EXPECTED)],
    ids=["fold_and_drop", "single_folded_note"],
)
def test_midi_positions_reports_adjustment_of_single_chord(
    client: TestClient,
    upload_dir: Path,
    pitches: tuple[int, ...],
    expected: dict,
) -> None:
    """A single changed chord gets an adjustment with note names."""
    _write_chord_midi(upload_dir / "chord.mid", pitches)
    body = _post_positions(client, "chord.mid")
    assert list(body) == ["0"]
    assert set(body["0"]) >= BASE_KEYS
    assert body["0"]["adjustment"] == expected


def test_midi_positions_playable_piece_has_no_adjustment(
    client: TestClient, upload_dir: Path
) -> None:
    """sample4 / Guitar needs no reduction: no position carries an adjustment."""
    _install_sample(upload_dir, PLAYABLE_SAMPLE)
    body = _post_positions(client, PLAYABLE_SAMPLE.name)
    assert body
    assert all("adjustment" not in value for value in body.values())


@pytest.mark.parametrize("frame_rate", [20, 10])
def test_midi_positions_adjustment_matches_domain(
    client: TestClient, upload_dir: Path, frame_rate: int
) -> None:
    """Adjusted indices and contents equal the domain adjustments (frame rate forwarded)."""
    _install_sample(upload_dir, FORMERLY_UNPLAYABLE_SAMPLE)
    expected = _domain_adjustments(frame_rate)
    assert expected

    body = _post_positions(client, FORMERLY_UNPLAYABLE_SAMPLE.name, midi_frame_rate=frame_rate)

    assert list(body) == [str(i) for i in range(len(body))]
    assert {int(k) for k, v in body.items() if "adjustment" in v} == {a.index for a in expected}
    for adjustment in expected:
        assert body[str(adjustment.index)]["adjustment"] == _adjustment_to_json(adjustment)


def test_midi_positions_changed_piece_keeps_existing_fields(
    client: TestClient, upload_dir: Path
) -> None:
    """Without the adjustment key, each position equals the domain position's to_json()."""
    _install_sample(upload_dir, FORMERLY_UNPLAYABLE_SAMPLE)
    expected = midi2optimal_positions(FORMERLY_UNPLAYABLE_SAMPLE, Guitar(), midi_frame_rate=20)

    body = _post_positions(client, FORMERLY_UNPLAYABLE_SAMPLE.name)

    assert len(body) == len(expected)
    for index, position in enumerate(expected):
        value = {k: v for k, v in body[str(index)].items() if k != "adjustment"}
        assert value == json.loads(json.dumps(position.to_json()))
