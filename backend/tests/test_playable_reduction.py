"""
Test suite for the reduction of unplayable chords (ticket T05 of epic robust-midi-import).
"""

import pytest
from pytest import mark

from backend.src.instruments.neck_instrument import (
    Banjo,
    Bass,
    Guitar,
    Guitarlele,
    Mandolin,
    NeckInstrument,
    Ukulele,
)
from backend.src.music_piece.arrangement.playable_reduction import (
    ChordAdjustment,
    VoicePriority,
    reduce_chord,
    reduce_to_playable,
)
from backend.src.music_piece.music_piece import MusicPiece
from backend.src.music_piece.timed_chord import TimedChord

INSTRUMENT_CLASSES = [Guitar, Ukulele, Banjo, Mandolin, Bass, Guitarlele]

PLAYABLE_CHORD = (48, 52, 55)
SEVEN_NOTE_CHORD = (40, 45, 50, 55, 59, 64, 67)
# Found by scanning sample1 on Guitar (range 40-76): fully in range, 4 notes, no valid position.
IN_RANGE_UNFINGERABLE_CHORD = (55, 63, 67, 70)


def has_valid_position(instrument: NeckInstrument, chord: tuple[int, ...]) -> bool:
    """True if at least one position of `chord` is valid on `instrument`."""
    return any(instrument.is_valid_position(p) for p in instrument.possible_positions(list(chord)))


def make_piece(chords: list[tuple[int, ...]], title: str = "Reduction Piece") -> MusicPiece:
    """A fresh piece with one second per chord, starting at 0.5 and spaced by 1.5 seconds."""
    piece = MusicPiece(title=title)
    for i, chord in enumerate(chords):
        piece.add_timed_chord(TimedChord(chord=chord, start_time=0.5 + 1.5 * i, duration=1.0))
    return piece


def snapshot(piece: MusicPiece) -> list[tuple[tuple[int, ...], float, float]]:
    """Comparable (chord, start_time, duration) of every timed chord."""
    return [(tc.chord, tc.start_time, tc.duration) for tc in piece.timed_chords]


# reduce_chord: single chord cases


def test_fixture_chords_are_what_the_tests_assume() -> None:
    """The hard-coded chords really are playable / unfingerable on Guitar."""
    guitar = Guitar()
    assert has_valid_position(guitar, PLAYABLE_CHORD)
    assert not has_valid_position(guitar, IN_RANGE_UNFINGERABLE_CHORD)
    low, high = guitar.range
    assert all(low <= n <= high for n in IN_RANGE_UNFINGERABLE_CHORD)


def test_playable_chord_untouched() -> None:
    """Playable chord untouched."""
    assert reduce_chord(PLAYABLE_CHORD, Guitar()) == PLAYABLE_CHORD


@mark.parametrize(
    ("chord", "instrument_class", "expected"),
    [
        pytest.param((30,), Guitar, (42,), id="low-note-folded-up"),
        pytest.param((90,), Guitar, (66,), id="high-note-folded-down"),
        pytest.param((36, 48), Guitar, (48,), id="fold-creates-duplicate"),
        pytest.param((49,), Ukulele, (61,), id="ukulele-below-range"),
    ],
)
def test_out_of_range_notes_are_folded(
    chord: tuple[int, ...], instrument_class: type[NeckInstrument], expected: tuple[int, ...]
) -> None:
    """Out of range notes are folded."""
    assert reduce_chord(chord, instrument_class()) == expected


def test_too_many_notes_melody_first_keeps_highest_and_lowest() -> None:
    """Too many notes melody first keeps highest and lowest."""
    guitar = Guitar()
    result = reduce_chord(SEVEN_NOTE_CHORD, guitar)
    assert len(result) <= 6
    assert 67 in result
    assert 40 in result
    assert set(result) <= set(SEVEN_NOTE_CHORD)
    assert has_valid_position(guitar, result)


def test_melody_first_is_the_default_priority() -> None:
    """Melody first is the default priority."""
    guitar = Guitar()
    assert reduce_chord(SEVEN_NOTE_CHORD, guitar) == reduce_chord(
        SEVEN_NOTE_CHORD, guitar, VoicePriority.MELODY_FIRST
    )


def test_too_many_notes_melody_first_drops_inner_voices_from_the_bottom() -> None:
    """Of the inner voices, the highest ones survive: whatever is dropped is below what is kept."""
    guitar = Guitar()
    result = reduce_chord(SEVEN_NOTE_CHORD, guitar)
    inner = SEVEN_NOTE_CHORD[1:-1]
    kept = [n for n in inner if n in result]
    dropped = [n for n in inner if n not in result]
    assert dropped
    assert all(d < k for d in dropped for k in kept)


def test_too_many_notes_bass_first_keeps_lowest() -> None:
    """Too many notes bass first keeps lowest."""
    guitar = Guitar()
    result = reduce_chord(SEVEN_NOTE_CHORD, guitar, VoicePriority.BASS_FIRST)
    assert 40 in result
    assert set(result) <= set(SEVEN_NOTE_CHORD)
    assert has_valid_position(guitar, result)


def test_in_range_unfingerable_chord_gives_playable_subset_with_highest_note() -> None:
    """In range unfingerable chord gives playable subset with highest note."""
    guitar = Guitar()
    result = reduce_chord(IN_RANGE_UNFINGERABLE_CHORD, guitar)
    assert result
    assert set(result) <= set(IN_RANGE_UNFINGERABLE_CHORD)
    assert max(IN_RANGE_UNFINGERABLE_CHORD) in result
    assert has_valid_position(guitar, result)


def test_in_range_unfingerable_chord_bass_first_keeps_lowest_note() -> None:
    """In range unfingerable chord bass first keeps lowest note."""
    guitar = Guitar()
    result = reduce_chord(IN_RANGE_UNFINGERABLE_CHORD, guitar, VoicePriority.BASS_FIRST)
    assert min(IN_RANGE_UNFINGERABLE_CHORD) in result
    assert has_valid_position(guitar, result)


def test_result_is_sorted_ascending() -> None:
    """Result is sorted ascending."""
    result = reduce_chord(SEVEN_NOTE_CHORD, Guitar())
    assert list(result) == sorted(result)


@mark.parametrize("instrument_class", INSTRUMENT_CLASSES)
@mark.parametrize("chord", [(0,), (127,), (0, 127), (10, 60, 120)], ids=str)
def test_extreme_chords_become_playable_on_every_instrument(
    chord: tuple[int, ...], instrument_class: type[NeckInstrument]
) -> None:
    """Extreme chords become playable on every instrument."""
    instrument = instrument_class()
    result = reduce_chord(chord, instrument)
    low, high = instrument.range
    assert result
    assert all(low <= n <= high for n in result)
    assert has_valid_position(instrument, result)


@mark.parametrize("priority", list(VoicePriority))
@mark.parametrize("instrument_class", INSTRUMENT_CLASSES)
def test_non_empty_chord_never_becomes_empty(
    instrument_class: type[NeckInstrument], priority: VoicePriority
) -> None:
    """Non empty chord never becomes empty."""
    instrument = instrument_class()
    low, high = instrument.range
    wide_chord = tuple(range(low - 5, high + 6, 3))
    assert reduce_chord(wide_chord, instrument, priority)


# Termination guarantee


@mark.parametrize("instrument_class", INSTRUMENT_CLASSES)
def test_every_in_range_note_has_a_valid_single_note_position(
    instrument_class: type[NeckInstrument],
) -> None:
    """Guards the assumption that thinning down to one note always ends."""
    instrument = instrument_class()
    low, high = instrument.range
    unplayable = [n for n in range(low, high + 1) if not has_valid_position(instrument, (n,))]
    assert unplayable == []


# reduce_to_playable


def test_reduce_to_playable_records_one_adjustment_per_changed_chord() -> None:
    """Reduce to playable records one adjustment per changed chord."""
    piece = make_piece([PLAYABLE_CHORD, (30,), (55, 59), (90,)])
    reduced, adjustments = reduce_to_playable(piece, Guitar())
    assert [tc.chord for tc in reduced.timed_chords] == [PLAYABLE_CHORD, (42,), (55, 59), (66,)]
    assert adjustments == [
        ChordAdjustment(index=1, original=(30,), played=(42,)),
        ChordAdjustment(index=3, original=(90,), played=(66,)),
    ]


def test_reduce_to_playable_playable_piece_has_no_adjustments() -> None:
    """Reduce to playable playable piece has no adjustments."""
    piece = make_piece([PLAYABLE_CHORD, (55, 59)])
    reduced, adjustments = reduce_to_playable(piece, Guitar())
    assert not adjustments
    assert snapshot(reduced) == snapshot(piece)


def test_reduce_to_playable_input_not_mutated() -> None:
    """Reduce to playable input not mutated."""
    piece = make_piece([PLAYABLE_CHORD, (30,), SEVEN_NOTE_CHORD, IN_RANGE_UNFINGERABLE_CHORD])
    before = snapshot(piece)
    reduced, _ = reduce_to_playable(piece, Guitar())
    assert snapshot(piece) == before
    assert reduced is not piece


def test_reduce_to_playable_preserves_timing_and_title() -> None:
    """Reduce to playable preserves timing and title."""
    piece = make_piece([PLAYABLE_CHORD, (30,), SEVEN_NOTE_CHORD], title="Keep Me")
    reduced, _ = reduce_to_playable(piece, Guitar())
    assert reduced.title == "Keep Me"
    assert len(reduced.timed_chords) == len(piece.timed_chords)
    for original, new in zip(piece.timed_chords, reduced.timed_chords, strict=True):
        assert new.start_time == original.start_time
        assert new.duration == original.duration


def test_reduce_to_playable_every_chord_has_a_valid_position() -> None:
    """Reduce to playable every chord has a valid position."""
    guitar = Guitar()
    piece = make_piece([(30,), (90,), SEVEN_NOTE_CHORD, IN_RANGE_UNFINGERABLE_CHORD, (36, 48)])
    reduced, _ = reduce_to_playable(piece, guitar)
    for timed_chord in reduced.timed_chords:
        assert has_valid_position(guitar, timed_chord.chord)


def test_reduce_to_playable_is_deterministic() -> None:
    """Reduce to playable is deterministic."""
    piece = make_piece([(30,), SEVEN_NOTE_CHORD, IN_RANGE_UNFINGERABLE_CHORD])
    first, first_adjustments = reduce_to_playable(piece, Guitar())
    second, second_adjustments = reduce_to_playable(piece, Guitar())
    assert snapshot(first) == snapshot(second)
    assert first_adjustments == second_adjustments


def test_reduce_to_playable_priority_is_forwarded() -> None:
    """Reduce to playable priority is forwarded."""
    piece = make_piece([SEVEN_NOTE_CHORD])
    reduced, _ = reduce_to_playable(piece, Guitar(), VoicePriority.BASS_FIRST)
    assert reduced.timed_chords[0].chord == reduce_chord(
        SEVEN_NOTE_CHORD, Guitar(), VoicePriority.BASS_FIRST
    )


def test_adjustment_is_immutable() -> None:
    """Adjustment is immutable."""
    adjustment = ChordAdjustment(index=0, original=(30,), played=(42,))
    with pytest.raises(AttributeError):
        adjustment.index = 1  # type: ignore[misc]


# Chords whose voices change order when folded (T05 audit A01): the original melody must
# survive even when a lower voice is folded above it.
VOICES_REORDERED_BY_FOLDING = [
    # sample1, chord 25 on Ukulele: 44 folds to 68, above the melody 63
    (Ukulele(), (37, 44, 51, 56, 63)),
    # sample1, chord 0 on Bass: every voice folds, the melody 70 lands on 46
    (Bass(), (55, 63, 67, 70)),
]


@mark.parametrize(("instrument", "chord"), VOICES_REORDERED_BY_FOLDING)
def test_melody_first_keeps_the_original_melody_after_folding(
    instrument: NeckInstrument, chord: tuple[int, ...]
) -> None:
    """MELODY_FIRST ranks voices on the original pitches, before folding."""
    played = reduce_chord(chord, instrument)
    melody = max(chord)
    low, high = instrument.range
    assert any(note in played for note in range(low, high + 1) if (note - melody) % 12 == 0)


@mark.parametrize(("instrument", "chord"), VOICES_REORDERED_BY_FOLDING)
def test_bass_first_keeps_the_original_bass_after_folding(
    instrument: NeckInstrument, chord: tuple[int, ...]
) -> None:
    """BASS_FIRST ranks voices on the original pitches, before folding."""
    played = reduce_chord(chord, instrument, VoicePriority.BASS_FIRST)
    bass = min(chord)
    low, high = instrument.range
    assert any(note in played for note in range(low, high + 1) if (note - bass) % 12 == 0)
