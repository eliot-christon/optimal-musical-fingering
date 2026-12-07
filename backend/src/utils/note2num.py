"""
This module provides a function to convert musical notes to their corresponding MIDI note numbers.
"""

import re

from .constants import MAX_MIDI_NOTE, MIN_MIDI_NOTE

# A note is an uppercase letter, an optional alteration (# or b) and an integer octave
NOTE_PATTERN = re.compile(r"(?P<letter>[A-G])(?P<alt>[#b]?)(?P<octave>-?\d+)")
LETTER_VALUES = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}


def note2num(note: str) -> int:
    """Convert a note to its corresponding number (midi note number, C-1 = 0, G9 = 127).

    Args:
        note (str): the note, e.g. "C4", "D#5", "Bb3"

    Returns:
        int: the MIDI note number

    Raises:
        ValueError: if the note is malformed or outside the MIDI range. The message
            contains the offending note.
    """
    match = NOTE_PATTERN.fullmatch(note)
    if match is None:
        if not note:
            msg = "Invalid note '': the note is empty"
            raise ValueError(msg)
        msg = (
            f"Invalid note {note!r}: expected an uppercase letter A-G, an optional # or b, "
            "and an integer octave (e.g. 'C4', 'D#5', 'Bb3')"
        )
        raise ValueError(msg)

    num = LETTER_VALUES[match["letter"]] + 12 * (int(match["octave"]) + 1)
    num += 1 * (match["alt"] == "#") - 1 * (match["alt"] == "b")

    if num < MIN_MIDI_NOTE or num > MAX_MIDI_NOTE:
        raise ValueError(
            f"The note {note!r} is not in the range of a midi note number (0-127), number is {num}"
        )

    return num
