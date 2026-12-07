"""
This is the test suite for the neck arrangement functionality.
"""

import hashlib
from pathlib import Path

import pretty_midi
import pytest
from pytest import mark, raises

from backend.src.api.midi2optimal_positions import midi2arrangement, midi2optimal_positions
from backend.src.instruments.neck_instrument import (
    Banjo,
    Bass,
    Guitar,
    Guitarlele,
    Mandolin,
    NeckInstrument,
    Ukulele,
)
from backend.src.music_piece.arrangement.build_position_graph import (
    PositionGraph,
    build_position_graph,
)
from backend.src.music_piece.arrangement.neck_arrangement import (
    NeckArrangement,
    neck_arrangement,
    neck_arrangement_with_adjustments,
)
from backend.src.music_piece.arrangement.playable_reduction import (
    VoicePriority,
    reduce_to_playable,
)
from backend.src.music_piece.music_piece import MusicPiece
from backend.src.music_piece.timed_chord import TimedChord
from backend.src.positions.neck_position import NeckPosition
from backend.src.utils.note2num import note2num

MIDI_SAMPLES_DIR = Path(__file__).parents[1] / "assets" / "midi_files"
SAMPLE1 = MIDI_SAMPLES_DIR / "test_sample1.mid"
SAMPLE4 = MIDI_SAMPLES_DIR / "test_sample4.mid"
SAMPLES = [MIDI_SAMPLES_DIR / f"test_sample{i}.mid" for i in range(1, 5)]
INSTRUMENT_CLASSES = [Guitar, Ukulele, Banjo, Mandolin, Bass, Guitarlele]

# Fingering of sample4 on Guitar captured before the single entry point refactor, as
# (strings, frets, fingers) per position: count, sha256 of repr(list of tuples), first/last 3.
SAMPLE4_GUITAR_COUNT = 106
SAMPLE4_GUITAR_SHA256 = "3fe55015ac882178547da1b49de5118af6f06bf9b9adacf80a10ccbec340bb0b"
SAMPLE4_GUITAR_FIRST_3 = [
    ([5], [4], [1]),
    ([2, 5], [0, 4], [0, 1]),
    ([5, 2], [4, 4], [1, 1]),
]
SAMPLE4_GUITAR_LAST_3 = [
    ([6, 3], [0, 4], [0, 4]),
    ([1], [0], [0]),
    ([1], [12], [4]),
]


def _fingering(positions: list[NeckPosition]) -> list[tuple[list, list, list]]:
    """Reduces positions to comparable (strings, frets, fingers) tuples."""
    return [(list(p.strings), list(p.frets), list(p.fingers)) for p in positions]


def test_neck_arrangement_basic() -> None:
    """Test basic neck arrangement functionality."""
    # Create a simple music piece with two chords (C major triad and G major triad in MIDI numbers)
    chord_1 = (48, 52, 55)
    chord_2 = (55, 59)
    tc1 = TimedChord(chord=chord_1, start_time=0.0, duration=1.0)
    tc2 = TimedChord(chord=chord_2, start_time=1.0, duration=1.0)
    piece = MusicPiece(title="Test Piece")
    piece.add_timed_chord(tc1)
    piece.add_timed_chord(tc2)

    instrument = Guitar()
    positions = neck_arrangement(music_piece=piece, instrument=instrument)

    assert isinstance(positions, list)
    assert len(positions) == 2
    for pos in positions:
        assert isinstance(pos, NeckPosition)
        assert instrument.is_valid_position(pos)


def test_neck_arrangement_from_midi() -> None:
    """Test neck arrangement functionality with a MIDI file."""
    # Flipped by T05: sample1 on Guitar used to raise ValueError (unplayable chords).
    midi_file_path = Path("backend/assets/midi_files/test_sample1.mid")
    music_piece = MusicPiece.from_midi(midi_file_path)
    instrument = Guitar()
    positions = neck_arrangement(music_piece=music_piece, instrument=instrument)
    assert len(positions) == len(music_piece.timed_chords)
    for position in positions:
        assert instrument.is_valid_position(position)


def test_neck_arrangement_from_midi_2() -> None:
    """Test neck arrangement functionality with a MIDI file."""
    midi_file_path = Path("backend/assets/midi_files/test_sample4.mid")
    music_piece = MusicPiece.from_midi(midi_file_path)
    instrument = Guitar()
    positions = neck_arrangement(music_piece=music_piece, instrument=instrument)
    assert isinstance(positions, list)
    assert len(positions) == len(music_piece.timed_chords)


def test_neck_arrangement_mandolin_with_g3() -> None:
    """A short piece containing G3 is arranged on the 4-course mandolin."""
    piece = MusicPiece(title="Mandolin Piece")
    piece.add_timed_chord(TimedChord(chord=(55, 62, 71), start_time=0.0, duration=1.0))
    piece.add_timed_chord(TimedChord(chord=(55,), start_time=1.0, duration=1.0))

    instrument = Mandolin()
    positions = neck_arrangement(music_piece=piece, instrument=instrument)

    assert len(positions) == 2
    for pos in positions:
        assert isinstance(pos, NeckPosition)
        assert instrument.is_valid_position(pos)


def test_midi2optimal_positions_parity_with_neck_arrangement() -> None:
    """Both entry points give the same fingering on sample4 / Guitar."""
    from_midi = midi2optimal_positions(SAMPLE4, Guitar())
    from_piece = neck_arrangement(MusicPiece.from_midi(SAMPLE4), Guitar())
    assert len(from_midi) == len(from_piece)
    assert _fingering(from_midi) == _fingering(from_piece)


def test_midi2optimal_positions_sample4_guitar_pinned() -> None:
    """The sample4 / Guitar fingering is unchanged compared with the pre-refactor output."""
    fingering = _fingering(midi2optimal_positions(SAMPLE4, Guitar()))
    assert len(fingering) == SAMPLE4_GUITAR_COUNT
    assert fingering[:3] == SAMPLE4_GUITAR_FIRST_3
    assert fingering[-3:] == SAMPLE4_GUITAR_LAST_3
    assert hashlib.sha256(repr(fingering).encode()).hexdigest() == SAMPLE4_GUITAR_SHA256


def test_neck_arrangement_empty_piece_raises_value_error() -> None:
    """An empty piece is a ValueError saying there are no notes, not an IndexError."""
    with raises(ValueError, match="(?i)no notes"):
        neck_arrangement(music_piece=MusicPiece(), instrument=Guitar())


def test_neck_arrangement_unreachable_terminal_raises_value_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """If no edge reaches the terminal node, neck_arrangement raises 'No valid arrangement'."""
    piece = MusicPiece()
    piece.add_timed_chord(TimedChord(chord=(48, 52, 55), start_time=0.0, duration=1.0))
    piece.add_timed_chord(TimedChord(chord=(55, 59), start_time=1.0, duration=1.0))

    def build_without_terminal_edges(
        music_piece: MusicPiece, instrument: NeckInstrument
    ) -> PositionGraph:
        position_graph = build_position_graph(music_piece, instrument)
        for node in position_graph.graph.nodes.values():
            node.edges = [
                edge for edge in node.edges if edge.to_node.id != position_graph.terminal_node_id
            ]
        return position_graph

    # The failure mode cannot be produced by a real piece (T05 territory), so the graph is patched.
    monkeypatch.setattr(
        "backend.src.music_piece.arrangement.neck_arrangement.build_position_graph",
        build_without_terminal_edges,
    )
    with raises(ValueError, match="No valid arrangement"):
        neck_arrangement(piece, Guitar())


def test_midi2optimal_positions_no_notes_file(tmp_path: Path) -> None:
    """A MIDI file without any note is a ValueError."""
    path = tmp_path / "empty.mid"
    pretty_midi.PrettyMIDI().write(str(path))
    with raises(ValueError, match="(?i)no notes"):
        midi2optimal_positions(path, Guitar())


@mark.parametrize("entry_point", ["midi2optimal_positions", "neck_arrangement"])
def test_formerly_unplayable_sample1_succeeds(entry_point: str) -> None:
    """sample1 on Guitar used to raise ValueError; since T05 both entry points succeed."""
    instrument = Guitar()
    if entry_point == "midi2optimal_positions":
        positions = midi2optimal_positions(SAMPLE1, instrument)
    else:
        positions = neck_arrangement(MusicPiece.from_midi(SAMPLE1), instrument)
    assert len(positions) > 0
    assert all(instrument.is_valid_position(p) for p in positions)


@mark.parametrize("instrument_class", INSTRUMENT_CLASSES)
@mark.parametrize("sample", SAMPLES, ids=lambda path: path.stem)
def test_every_sample_is_arranged_on_every_instrument(
    sample: Path, instrument_class: type[NeckInstrument]
) -> None:
    """All 24 sample x instrument combinations succeed with one valid position per chord."""
    piece = MusicPiece.from_midi(sample)
    instrument = instrument_class()
    positions = neck_arrangement(piece, instrument)
    assert len(positions) == len(piece.timed_chords)
    for position in positions:
        assert instrument.is_valid_position(position)


def _played_pitches(instrument: NeckInstrument, position: NeckPosition) -> set[int]:
    """MIDI numbers sounded by a position (empty for an invalid position)."""
    return {note2num(n) for n in instrument.get_notes(position) if n is not None}


@mark.parametrize("sample", [SAMPLE4, SAMPLE1], ids=lambda path: path.stem)
def test_with_adjustments_same_positions_as_neck_arrangement(sample: Path) -> None:
    """The new function gives the same fingering as neck_arrangement."""
    piece = MusicPiece.from_midi(sample)
    result = neck_arrangement_with_adjustments(piece, Guitar())
    assert isinstance(result, NeckArrangement)
    assert _fingering(result.positions) == _fingering(neck_arrangement(piece, Guitar()))


def test_with_adjustments_playable_piece_has_no_adjustment() -> None:
    """sample4 / Guitar is playable as written: no adjustment."""
    piece = MusicPiece.from_midi(SAMPLE4)
    assert not neck_arrangement_with_adjustments(piece, Guitar()).adjustments


def test_with_adjustments_match_the_reduction() -> None:
    """sample1 / Guitar adjustments are exactly those of reduce_to_playable."""
    piece = MusicPiece.from_midi(SAMPLE1)
    adjustments = neck_arrangement_with_adjustments(piece, Guitar()).adjustments
    assert adjustments
    assert adjustments == reduce_to_playable(piece, Guitar())[1]


def test_with_adjustments_forwards_priority() -> None:
    """The priority argument reaches the reduction."""
    piece = MusicPiece.from_midi(SAMPLE1)
    adjustments = neck_arrangement_with_adjustments(
        piece, Guitar(), VoicePriority.BASS_FIRST
    ).adjustments
    assert adjustments == reduce_to_playable(piece, Guitar(), VoicePriority.BASS_FIRST)[1]


@mark.parametrize("instrument_class", INSTRUMENT_CLASSES)
def test_with_adjustments_index_aligned_with_positions(
    instrument_class: type[NeckInstrument],
) -> None:
    """Each adjustment's index points at the position that plays its `played` chord."""
    piece = MusicPiece.from_midi(SAMPLE1)
    instrument = instrument_class()
    result = neck_arrangement_with_adjustments(piece, instrument)
    indices = [a.index for a in result.adjustments]
    assert indices == sorted(set(indices))
    for adjustment in result.adjustments:
        assert 0 <= adjustment.index < len(result.positions)
        position = result.positions[adjustment.index]
        assert _played_pitches(instrument, position) == set(adjustment.played)


def test_with_adjustments_unchanged_chords_played_as_written() -> None:
    """Chords without an adjustment are played exactly as written in the piece."""
    piece = MusicPiece.from_midi(SAMPLE1)
    instrument = Guitar()
    result = neck_arrangement_with_adjustments(piece, instrument)
    adjusted = {a.index for a in result.adjustments}
    unchanged = [i for i in range(len(piece.timed_chords)) if i not in adjusted]
    assert unchanged
    for i in unchanged:
        assert _played_pitches(instrument, result.positions[i]) == set(piece.timed_chords[i].chord)


def test_with_adjustments_empty_piece_raises_value_error() -> None:
    """An empty piece is a ValueError saying there are no notes."""
    with raises(ValueError, match="(?i)no notes"):
        neck_arrangement_with_adjustments(MusicPiece(), Guitar())


def test_with_adjustments_does_not_modify_the_input_piece() -> None:
    """Reducing chords works on a copy: the caller's piece keeps its original chords."""
    piece = MusicPiece.from_midi(SAMPLE1)
    before = [list(tc.chord) for tc in piece.timed_chords]
    neck_arrangement_with_adjustments(piece, Guitar())
    assert [list(tc.chord) for tc in piece.timed_chords] == before


def test_neck_arrangement_result_is_immutable() -> None:
    """The result object is a frozen dataclass."""
    piece = MusicPiece.from_midi(SAMPLE4)
    result = neck_arrangement_with_adjustments(piece, Guitar())
    with raises(AttributeError):
        result.positions = []  # type: ignore[misc]
    with raises(AttributeError):
        result.adjustments = []  # type: ignore[misc]


def test_midi2arrangement_exposes_the_adjustments() -> None:
    """sample1 / Guitar adjustments are those of the reduction; sample4 / Guitar has none."""
    expected = reduce_to_playable(MusicPiece.from_midi(SAMPLE1, fs=20), Guitar())[1]
    assert expected
    assert midi2arrangement(SAMPLE1, Guitar(), midi_frame_rate=20).adjustments == expected
    assert not midi2arrangement(SAMPLE4, Guitar(), midi_frame_rate=20).adjustments


@mark.parametrize("sample", [SAMPLE4, SAMPLE1], ids=lambda path: path.stem)
def test_midi2arrangement_positions_match_midi2optimal_positions(sample: Path) -> None:
    """midi2arrangement and midi2optimal_positions give the same fingering."""
    arrangement = midi2arrangement(sample, Guitar())
    assert _fingering(arrangement.positions) == _fingering(midi2optimal_positions(sample, Guitar()))
