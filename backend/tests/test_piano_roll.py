"""
This is the test suite for the PianoRoll class.
"""

from pathlib import Path

import pretty_midi
import pytest

from backend.src.music_piece.piano_roll import PianoRoll

PATH_TO_MIDI_FILE = Path("backend/assets/midi_files/test_sample3.mid")
FS = 20
C4, E4, BASS_DRUM = 60, 64, 36
SUSTAIN_PEDAL = 64

basic_roll = [[False, True, False, False], [True, True, False, False], [False, True, True, False]]


def test_piano_roll_initialization() -> None:
    """Test the initialization of a PianoRoll object."""
    piano_roll = PianoRoll(roll=basic_roll, frame_rate=30)
    assert piano_roll.roll == basic_roll
    assert piano_roll.frame_rate == 30


def test_piano_roll_from_midi() -> None:
    """Test the creation of a PianoRoll object from a MIDI file."""
    piano_roll = PianoRoll.from_midi(PATH_TO_MIDI_FILE)
    assert isinstance(piano_roll, PianoRoll)
    assert piano_roll.frame_rate == 20
    assert len(piano_roll.roll) == 128


def test_transposed_roll() -> None:
    """Test the transposed version of the piano roll."""
    piano_roll = PianoRoll(roll=basic_roll, frame_rate=30)
    transposed = piano_roll.transposed_roll
    assert len(transposed) == 4
    assert len(transposed[0]) == 3
    assert transposed == [
        [False, True, False],
        [True, True, True],
        [False, False, True],
        [False, False, False],
    ]


def _write_midi(path: Path, *instruments: pretty_midi.Instrument) -> Path:
    """Writes a MIDI file holding the given instruments and returns its path."""
    midi = pretty_midi.PrettyMIDI()
    midi.instruments.extend(instruments)
    midi.write(path.as_posix())
    return path


def _track(
    pitch: int, start: float, end: float, *, is_drum: bool = False
) -> pretty_midi.Instrument:
    """One instrument playing a single note."""
    instrument = pretty_midi.Instrument(program=0, is_drum=is_drum)
    instrument.notes.append(pretty_midi.Note(velocity=100, pitch=pitch, start=start, end=end))
    return instrument


def test_from_midi_merges_tracks_of_different_lengths(tmp_path: Path) -> None:
    """Tracks of different lengths are padded to the widest one, every note is kept."""
    path = _write_midi(tmp_path / "two.mid", _track(C4, 0.0, 1.0), _track(E4, 0.0, 3.0))
    roll = PianoRoll.from_midi(path, fs=FS).roll
    assert len(roll) == 128
    assert len({len(row) for row in roll}) == 1
    assert len(roll[0]) >= 60
    assert roll[C4][0]
    assert not roll[C4][50]
    assert roll[E4][0]
    assert roll[E4][50]


def test_from_midi_ignores_drum_tracks(tmp_path: Path) -> None:
    """A drum track adds no pitch and does not stretch the roll."""
    pitched_only = _write_midi(tmp_path / "pitched.mid", _track(C4, 0.0, 1.0))
    with_drums = _write_midi(
        tmp_path / "drums.mid", _track(C4, 0.0, 1.0), _track(BASS_DRUM, 0.0, 5.0, is_drum=True)
    )
    expected = PianoRoll.from_midi(pitched_only, fs=FS).roll
    roll = PianoRoll.from_midi(with_drums, fs=FS).roll
    assert not any(roll[BASS_DRUM])
    assert len(roll[0]) == len(expected[0])
    assert roll == expected


def test_from_midi_without_instruments_gives_empty_rows(tmp_path: Path) -> None:
    """A file with no instruments gives 128 empty rows, not an exception."""
    piano_roll = PianoRoll.from_midi(_write_midi(tmp_path / "empty.mid"), fs=FS)
    assert piano_roll.roll == [[] for _ in range(128)]
    assert piano_roll.transposed_roll == []


def test_from_midi_with_only_drums_gives_empty_rows(tmp_path: Path) -> None:
    """A file with only drum tracks is treated like a file with no instruments."""
    path = _write_midi(tmp_path / "drums_only.mid", _track(BASS_DRUM, 0.0, 2.0, is_drum=True))
    piano_roll = PianoRoll.from_midi(path, fs=FS)
    assert piano_roll.roll == [[] for _ in range(128)]
    assert piano_roll.transposed_roll == []


def test_from_midi_ignores_sustain_pedal(tmp_path: Path) -> None:
    """The sustain pedal (CC64) does not extend a note."""
    track = _track(C4, 0.0, 0.5)
    track.control_changes.extend(
        [
            pretty_midi.ControlChange(number=SUSTAIN_PEDAL, value=127, time=0.0),
            pretty_midi.ControlChange(number=SUSTAIN_PEDAL, value=0, time=2.0),
        ]
    )
    roll = PianoRoll.from_midi(_write_midi(tmp_path / "pedal.mid", track), fs=FS).roll
    assert roll[C4][0]
    assert not roll[C4][20]


def test_roll_built_without_onsets_has_none() -> None:
    """A hand-built roll has no onset data."""
    piano_roll = PianoRoll(roll=basic_roll, frame_rate=30)
    assert piano_roll.onsets is None


def test_roll_built_with_onsets_exposes_them() -> None:
    """Onsets passed at construction are returned unchanged."""
    onsets = [[True, False, False, False], [False] * 4, [False] * 4]
    piano_roll = PianoRoll(roll=basic_roll, frame_rate=30, onsets=onsets)
    assert piano_roll.onsets == onsets


def test_from_midi_onsets_mark_note_start(tmp_path: Path) -> None:
    """A single note has an onset on its first frame only."""
    path = _write_midi(tmp_path / "one.mid", _track(C4, 0.0, 0.5))
    onsets = PianoRoll.from_midi(path, fs=FS).onsets
    assert onsets is not None
    assert len(onsets) == 128
    assert onsets[C4][0]
    assert not onsets[C4][5]


def test_from_midi_onsets_have_same_shape_as_roll(tmp_path: Path) -> None:
    """Onsets are 128 rows with the same number of frames as the roll."""
    path = _write_midi(tmp_path / "shape.mid", _track(C4, 0.0, 0.5), _track(E4, 0.0, 3.0))
    piano_roll = PianoRoll.from_midi(path, fs=FS)
    assert piano_roll.onsets is not None
    assert [len(row) for row in piano_roll.onsets] == [len(row) for row in piano_roll.roll]


def test_from_midi_onsets_back_to_back_notes(tmp_path: Path) -> None:
    """Two consecutive notes of the same pitch each have an onset."""
    track = pretty_midi.Instrument(program=0)
    track.notes.append(pretty_midi.Note(velocity=100, pitch=C4, start=0.0, end=0.5))
    track.notes.append(pretty_midi.Note(velocity=100, pitch=C4, start=0.5, end=1.0))
    onsets = PianoRoll.from_midi(_write_midi(tmp_path / "two.mid", track), fs=FS).onsets
    assert onsets is not None
    assert onsets[C4][0]
    assert onsets[C4][10]
    assert not onsets[C4][5]


def test_from_midi_drum_notes_give_no_onset(tmp_path: Path) -> None:
    """Drum notes never produce an onset."""
    path = _write_midi(
        tmp_path / "drums.mid", _track(C4, 0.0, 1.0), _track(BASS_DRUM, 0.0, 1.0, is_drum=True)
    )
    onsets = PianoRoll.from_midi(path, fs=FS).onsets
    assert onsets is not None
    assert not any(onsets[BASS_DRUM])
    assert onsets[C4][0]


def test_from_midi_without_instruments_gives_empty_onsets(tmp_path: Path) -> None:
    """A file with no instruments gives 128 empty onset rows."""
    piano_roll = PianoRoll.from_midi(_write_midi(tmp_path / "empty.mid"), fs=FS)
    assert piano_roll.onsets == [[] for _ in range(128)]


def test_roll_with_onsets_of_another_shape_is_rejected() -> None:
    """Onsets that do not match the roll's shape are refused at construction."""
    with pytest.raises(ValueError, match="same shape"):
        PianoRoll(roll=basic_roll, frame_rate=1, onsets=[row[:-1] for row in basic_roll])
