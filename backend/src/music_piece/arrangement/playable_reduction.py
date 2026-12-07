"""
This module turns the chords an instrument cannot play into playable versions.

A chord with no valid position has its voices ranked by importance on the original
pitches, then each voice is folded by whole octaves into the instrument's range, and the
chord is thinned one voice at a time, least important first, until it can be played.
Chords that are already playable are left exactly as they are.

Each changed chord is reported with the fate of every original note: unchanged, folded
(moved by octaves, from which pitch to which) or dropped. A note folded onto a pitch that
is played anyway counts as folded, never as dropped: its pitch class is still heard.
"""

from dataclasses import dataclass
from enum import Enum

from backend.src.instruments.neck_instrument import NeckInstrument
from backend.src.music_piece.music_piece import MusicPiece
from backend.src.music_piece.timed_chord import TimedChord
from backend.src.utils.constants import NOTES_PER_OCTAVE


class VoicePriority(Enum):
    """Which voices of a chord to keep first when it has to be thinned."""

    MELODY_FIRST = "melody_first"
    """Keep the highest note, then the lowest, then the inner voices from highest to lowest."""

    BASS_FIRST = "bass_first"
    """Keep the lowest note, then the highest, then the inner voices from highest to lowest."""


@dataclass(frozen=True)
class ChordAdjustment:
    """A chord changed to make it playable: its index in the piece, before and after.

    `folded` lists the original notes moved by octaves into range whose new pitch is played,
    as (original pitch, played pitch) pairs sorted by original pitch. This includes a note
    folded onto a pitch the chord already had. `dropped` lists, in ascending order, the
    original notes whose (folded) pitch is not played at all. Every other original note is
    played unchanged.
    """

    index: int
    original: tuple[int, ...]
    played: tuple[int, ...]
    folded: tuple[tuple[int, int], ...]
    dropped: tuple[int, ...]


def is_playable(chord: tuple[int, ...], instrument: NeckInstrument) -> bool:
    """Whether the chord has at least one valid position on the instrument."""
    # Each note needs its own string: skip enumerating positions that cannot be valid
    # (it grows fast with the number of notes, and dense MIDI chords are common)
    if len(set(chord)) > len(instrument.open_strings):
        return False
    return any(
        instrument.is_valid_position(position)
        for position in instrument.possible_positions(list(chord))
    )


def fold_note(note: int, instrument: NeckInstrument) -> int:
    """Moves the note by whole octaves into the instrument's range.

    Every instrument spans at least an octave, so the note always lands in range.
    """
    low, high = instrument.range
    while note < low:
        note += NOTES_PER_OCTAVE
    while note > high:
        note -= NOTES_PER_OCTAVE
    return note


def keep_order(chord: tuple[int, ...], priority: VoicePriority) -> list[int]:
    """The notes of the chord, from the one to keep most to the one to drop first."""
    notes = sorted(set(chord))
    if len(notes) <= 1:
        return notes
    lowest, highest, inner = notes[0], notes[-1], notes[-2:0:-1]
    if priority is VoicePriority.BASS_FIRST:
        return [lowest, highest, *inner]
    return [highest, lowest, *inner]


def reduce_chord(
    chord: tuple[int, ...],
    instrument: NeckInstrument,
    priority: VoicePriority = VoicePriority.MELODY_FIRST,
) -> tuple[int, ...]:
    """Returns a playable version of the chord (the chord itself if already playable).

    The voices are ranked on their original pitches (so folding never turns an inner
    voice into the "melody"), then folded by octaves into range. When two voices fold onto
    the same pitch, the more important one is kept. Voices are then dropped one at a time,
    least important first, until the chord can be played. A non-empty chord never becomes
    empty.
    """
    if not chord or is_playable(chord, instrument):
        return chord

    kept: list[int] = []
    for note in keep_order(chord, priority):
        folded = fold_note(note, instrument)
        if folded not in kept:
            kept.append(folded)
    while len(kept) > 1 and not is_playable(tuple(sorted(kept)), instrument):
        kept.pop()
    return tuple(sorted(kept))


def describe_adjustment(
    index: int,
    original: tuple[int, ...],
    played: tuple[int, ...],
    instrument: NeckInstrument,
) -> ChordAdjustment:
    """Builds the adjustment of a changed chord, with the fate of each original note.

    Folding is deterministic, so each note's fate follows from the chords before and after:
    a note whose folded pitch is played was kept (folded if that pitch differs), any other
    note was dropped.
    """
    played_notes = set(played)
    folded: list[tuple[int, int]] = []
    dropped: list[int] = []
    for note in sorted(set(original)):
        target = fold_note(note, instrument)
        if target not in played_notes:
            dropped.append(note)
        elif target != note:
            folded.append((note, target))
    return ChordAdjustment(index, original, played, tuple(folded), tuple(dropped))


def reduce_to_playable(
    music_piece: MusicPiece,
    instrument: NeckInstrument,
    priority: VoicePriority = VoicePriority.MELODY_FIRST,
) -> tuple[MusicPiece, list[ChordAdjustment]]:
    """Returns a copy of the piece where every chord is playable, and what was changed.

    Start times and durations are kept and the input piece is not modified. There is one
    adjustment per changed chord, giving its index, original and played notes, and which
    notes were folded or dropped (see `ChordAdjustment`).
    """
    reduced = MusicPiece(title=music_piece.title)
    adjustments: list[ChordAdjustment] = []
    for index, timed_chord in enumerate(music_piece.timed_chords):
        played = reduce_chord(timed_chord.chord, instrument, priority)
        if played != timed_chord.chord:
            adjustments.append(describe_adjustment(index, timed_chord.chord, played, instrument))
        reduced.add_timed_chord(
            TimedChord(
                chord=played, start_time=timed_chord.start_time, duration=timed_chord.duration
            )
        )
    return reduced, adjustments
