"""
This module provides functionality for working with piano rolls.
"""

from collections.abc import Iterable
from pathlib import Path

import pretty_midi


class MidiFileError(Exception):
    """Raised when a file cannot be read as a MIDI file."""


class PianoRoll:
    """
    A PianoRoll is a representation of musical notes over time, where rows correspond to pitches
    and columns correspond to time frames.

    The roll is a 2D array where each element is a boolean indicating the presence of a note.
    Optional onsets, with the same shape, are True where a note is struck: they tell a note
    struck again apart from a note held, which the roll alone cannot.
    """

    def __init__(
        self,
        roll: Iterable[Iterable[bool]],
        frame_rate: int = 20,
        onsets: Iterable[Iterable[bool]] | None = None,
    ) -> None:
        """Initializes a PianoRoll object. Always stores roll (and onsets) as lists of lists.

        Raises:
            ValueError: if onsets are given and their shape differs from the roll's.
        """
        self.__roll = [list(row) for row in roll]
        self.__onsets = None if onsets is None else [list(row) for row in onsets]
        if self.__onsets is not None and [len(row) for row in self.__onsets] != [
            len(row) for row in self.__roll
        ]:
            msg = "onsets must have the same shape as the roll"
            raise ValueError(msg)
        self.frame_rate = frame_rate

    @classmethod
    def from_midi(cls, midi_path: Path, fs: int = 20) -> "PianoRoll":
        """
        Creates a PianoRoll object from a MIDI file.

        All pitched tracks are merged, the shorter ones padded with silence. Drum tracks
        are ignored (their notes are not pitches) and so is the sustain pedal (CC64): a
        note lasts as long as it is held. A file with no pitched track gives 128 empty rows.

        Raises:
            MidiFileError: if the file cannot be parsed as a MIDI file.
        """
        try:
            midi_data = pretty_midi.PrettyMIDI(midi_path.as_posix())
        # The MIDI parser raises many unrelated exception types (OSError, EOFError,
        # KeyError, ...) on corrupt input; any of them means "not a readable MIDI file".
        except Exception as e:  # pylint: disable=broad-exception-caught
            msg = f"File '{midi_path.name}' is not a valid MIDI file"
            raise MidiFileError(msg) from e

        midi_data.instruments = [instr for instr in midi_data.instruments if not instr.is_drum]
        # pretty_midi pads every track to the longest one and gives a (128, 0) roll when
        # there is no track; pedal_threshold=None ignores the sustain pedal
        piano_roll = midi_data.get_piano_roll(fs=fs, pedal_threshold=None)

        # Convert to boolean (note present or not)
        note_on = piano_roll > 0

        # A note is struck on the first frame pretty_midi gives it: int(start * fs).
        # Notes shorter than one frame are not in the roll, so they get no onset either.
        width = note_on.shape[1]
        onsets = [[False] * width for _ in range(note_on.shape[0])]
        for instrument in midi_data.instruments:
            for note in instrument.notes:
                start, end = int(note.start * fs), int(note.end * fs)
                # a velocity-0 note is silent in the roll, it must not split a held note
                if note.velocity > 0 and start < min(end, width):
                    onsets[note.pitch][start] = True

        return cls(roll=note_on, frame_rate=fs, onsets=onsets)

    @property
    def roll(self) -> list[list[bool]]:
        """Returns the piano roll as a 2D list."""
        return self.__roll

    @property
    def onsets(self) -> list[list[bool]] | None:
        """Returns where notes are struck (same shape as the roll), or None if unknown."""
        return self.__onsets

    @property
    def transposed_onsets(self) -> list[list[bool]] | None:
        """Returns the onsets frame by frame (like transposed_roll), or None if unknown."""
        if self.__onsets is None:
            return None
        return [list(frame) for frame in zip(*self.__onsets, strict=False)]

    @property
    def transposed_roll(self) -> list[list[bool]]:
        """Returns the transposed version of the piano roll."""
        return [list(row) for row in zip(*self.__roll, strict=False)]

    def to_ascii(self) -> str:
        """
        Converts the piano roll to an ASCII representation.
        """
        # reverse the roll so high notes are at the top
        reversed_roll = self.__roll[::-1]
        return "\n".join("".join("#" if col else "." for col in row) for row in reversed_roll)
