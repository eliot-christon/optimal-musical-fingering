"""
Tests for the MusicPiece class, which represents a musical piece with timed chords.
"""

from pathlib import Path

import pretty_midi
import pytest

from backend.src.music_piece.music_piece import MusicPiece
from backend.src.music_piece.piano_roll import PianoRoll

PATH_TO_MIDI_FILE = Path("backend/assets/midi_files/test_sample1.mid")
FS = 20
C4, E4 = 60, 64


def _roll(frames: int, on: dict[int, list[int]], fs: int = 1) -> PianoRoll:
    """Builds a 128-row roll of `frames` columns; `on` maps a pitch to its sounding frames."""
    rows = [[False] * frames for _ in range(128)]
    for pitch, sounding in on.items():
        for frame in sounding:
            rows[pitch][frame] = True
    return PianoRoll(roll=rows, frame_rate=fs)


def _summary(piece: MusicPiece) -> list[tuple[tuple[int, ...], float, float]]:
    """(chord, start_time, duration) for each timed chord of the piece."""
    return [(tc.chord, tc.start_time, tc.duration) for tc in piece.timed_chords]


def _write_midi(path: Path, *instruments: pretty_midi.Instrument) -> Path:
    """Writes a MIDI file holding the given instruments and returns its path."""
    midi = pretty_midi.PrettyMIDI()
    midi.instruments.extend(instruments)
    midi.write(path.as_posix())
    return path


def _instrument(*notes: tuple[int, float, float]) -> pretty_midi.Instrument:
    """One instrument playing the given (pitch, start, end) notes."""
    instrument = pretty_midi.Instrument(program=0)
    for pitch, start, end in notes:
        instrument.notes.append(pretty_midi.Note(velocity=100, pitch=pitch, start=start, end=end))
    return instrument


def _assert_summary_close(
    piece: MusicPiece, expected: list[tuple[tuple[int, ...], float, float]], tol: float
) -> None:
    """Chords must match exactly, times within `tol`."""
    actual = _summary(piece)
    assert [chord for chord, _, _ in actual] == [chord for chord, _, _ in expected]
    for (_, start, duration), (_, exp_start, exp_duration) in zip(actual, expected, strict=True):
        assert start == pytest.approx(exp_start, abs=tol)
        assert duration == pytest.approx(exp_duration, abs=tol)


def test_music_piece_initialization() -> None:
    """Test the initialization of a MusicPiece object."""
    piece = MusicPiece(title="Test Piece")
    assert piece.title == "Test Piece"
    assert not piece.timed_chords


def test_music_piece_from_midi() -> None:
    """Test the creation of a MusicPiece object from a MIDI file."""
    piece = MusicPiece.from_midi(PATH_TO_MIDI_FILE)
    assert isinstance(piece, MusicPiece)
    assert piece.title == "test_sample1"
    assert len(piece.timed_chords) > 0
    assert piece.timed_chords[0].chord == (55, 63, 67, 70)
    assert piece.timed_chords[1].start_time - piece.timed_chords[0].start_time > 1
    assert piece.timed_chords[-1].chord == (51,)
    assert piece.timed_chords[-1].duration > 0.2


# Roll-level segmentation (hand-built rolls, fs=1)


def test_rest_between_identical_chords_gives_two_chords() -> None:
    """A silent frame ends the chord: C, rest, C is two chords."""
    piece = MusicPiece.from_roll(_roll(3, {C4: [0, 2]}))
    assert _summary(piece) == [((C4,), 0.0, 1.0), ((C4,), 2.0, 1.0)]


def test_rest_between_different_chords() -> None:
    """Regression guard: C, rest, E keeps the right starts and durations."""
    piece = MusicPiece.from_roll(_roll(3, {C4: [0], E4: [2]}))
    assert _summary(piece) == [((C4,), 0.0, 1.0), ((E4,), 2.0, 1.0)]


def test_sustained_chord_with_added_note() -> None:
    """A change of the sounding set starts a new chord."""
    piece = MusicPiece.from_roll(_roll(2, {C4: [0, 1], E4: [1]}))
    assert _summary(piece) == [((C4,), 0.0, 1.0), ((C4, E4), 1.0, 1.0)]


def test_chord_on_last_frame() -> None:
    """A chord sounding only on the last frame is kept."""
    piece = MusicPiece.from_roll(_roll(3, {C4: [2]}))
    assert _summary(piece) == [((C4,), 2.0, 1.0)]


def test_note_held_over_several_frames_is_one_chord() -> None:
    """Without onset data, an unchanged sounding set is one chord."""
    piece = MusicPiece.from_roll(_roll(4, {C4: [0, 1, 2, 3]}))
    assert _summary(piece) == [((C4,), 0.0, 4.0)]


def test_chord_ending_before_trailing_rest_keeps_its_duration() -> None:
    """A rest at the end of the roll is not folded into the last chord."""
    piece = MusicPiece.from_roll(_roll(4, {C4: [0, 1]}))
    assert _summary(piece) == [((C4,), 0.0, 2.0)]


def test_frame_rate_scales_times() -> None:
    """Start times and durations are expressed in seconds."""
    piece = MusicPiece.from_roll(_roll(4, {C4: [0], E4: [2, 3]}, fs=2))
    assert _summary(piece) == [((C4,), 0.0, 0.5), ((E4,), 1.0, 1.0)]


def test_all_silent_roll_gives_empty_piece() -> None:
    """An all-silent roll gives no chord and no exception."""
    piece = MusicPiece.from_roll(_roll(3, {}))
    assert not piece.timed_chords


def test_zero_width_roll_gives_empty_piece() -> None:
    """A roll of 128 empty rows gives no chord."""
    piece = MusicPiece.from_roll(PianoRoll(roll=[[] for _ in range(128)], frame_rate=1))
    assert not piece.timed_chords


# Roll-level segmentation with onset data


def test_onset_inside_held_note_starts_new_chord() -> None:
    """With onsets, a re-attack on a frame where the set is unchanged splits the chord."""
    base = _roll(2, {C4: [0, 1]})
    onsets = [[False] * 2 for _ in range(128)]
    onsets[C4] = [True, True]
    piece = MusicPiece.from_roll(PianoRoll(roll=base.roll, frame_rate=1, onsets=onsets))
    assert _summary(piece) == [((C4,), 0.0, 1.0), ((C4,), 1.0, 1.0)]


def test_roll_with_onsets_only_at_start_is_one_chord() -> None:
    """With onsets, a held note attacked once stays one chord."""
    base = _roll(3, {C4: [0, 1, 2]})
    onsets = [[False] * 3 for _ in range(128)]
    onsets[C4][0] = True
    piece = MusicPiece.from_roll(PianoRoll(roll=base.roll, frame_rate=1, onsets=onsets))
    assert _summary(piece) == [((C4,), 0.0, 3.0)]


def test_onset_after_rest_does_not_duplicate_chord() -> None:
    """An onset on the first frame after a rest gives one chord, not two."""
    base = _roll(3, {C4: [0, 2]})
    onsets = [[False] * 3 for _ in range(128)]
    onsets[C4][0] = True
    onsets[C4][2] = True
    piece = MusicPiece.from_roll(PianoRoll(roll=base.roll, frame_rate=1, onsets=onsets))
    assert _summary(piece) == [((C4,), 0.0, 1.0), ((C4,), 2.0, 1.0)]


# MIDI-level segmentation (pretty_midi files, fs=20)


def test_midi_back_to_back_reattack_gives_two_chords(tmp_path: Path) -> None:
    """C4 struck again with no gap is two chords."""
    path = _write_midi(tmp_path / "reattack.mid", _instrument((C4, 0.0, 0.5), (C4, 0.5, 1.0)))
    piece = MusicPiece.from_midi(path, fs=FS)
    _assert_summary_close(piece, [((C4,), 0.0, 0.5), ((C4,), 0.5, 0.5)], tol=1 / FS)


def test_midi_reattack_inside_held_chord(tmp_path: Path) -> None:
    """E4 struck again while C4 is held splits the chord, the pitch set is unchanged."""
    path = _write_midi(
        tmp_path / "held.mid", _instrument((C4, 0.0, 1.0), (E4, 0.0, 0.5), (E4, 0.5, 1.0))
    )
    piece = MusicPiece.from_midi(path, fs=FS)
    _assert_summary_close(piece, [((C4, E4), 0.0, 0.5), ((C4, E4), 0.5, 0.5)], tol=1 / FS)


def test_midi_single_note_is_one_chord(tmp_path: Path) -> None:
    """A single held note is a single chord."""
    path = _write_midi(tmp_path / "single.mid", _instrument((C4, 0.0, 1.0)))
    piece = MusicPiece.from_midi(path, fs=FS)
    _assert_summary_close(piece, [((C4,), 0.0, 1.0)], tol=1 / FS)


def test_midi_rest_between_identical_notes(tmp_path: Path) -> None:
    """A gap between two C4 notes gives two chords starting at the note starts."""
    path = _write_midi(tmp_path / "rest.mid", _instrument((C4, 0.0, 0.5), (C4, 1.0, 1.5)))
    piece = MusicPiece.from_midi(path, fs=FS)
    _assert_summary_close(piece, [((C4,), 0.0, 0.5), ((C4,), 1.0, 0.5)], tol=1 / FS)


def test_midi_empty_file_gives_empty_piece(tmp_path: Path) -> None:
    """A MIDI file with no instruments gives an empty piece."""
    piece = MusicPiece.from_midi(_write_midi(tmp_path / "empty.mid"), fs=FS)
    assert not piece.timed_chords
