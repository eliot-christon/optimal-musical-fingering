"""
This module provides functionality for working with music pieces, including
representation, and manipulation.
"""

from pathlib import Path

from backend.src.music_piece.piano_roll import PianoRoll
from backend.src.music_piece.timed_chord import TimedChord


class MusicPiece:
    """
    Class representing a music piece.
    A music piece represents a collection of chords or single notes (timed chords).

    optionally:
        - The title of the piece
    """

    def __init__(self, title: str = "") -> None:
        """Initializes a MusicPiece object.

        Args:
            title (str): The title of the music piece.
        """
        self.__title = title
        self.__timed_chords: list[TimedChord] = []

    @classmethod
    def from_roll(cls, roll: PianoRoll, title: str = "") -> "MusicPiece":
        """Creates a MusicPiece object from a piano roll.

        One timed chord per articulated chord. A new chord starts when the set of sounding
        notes changes, or when one of them is struck again (if the roll knows its onsets).
        A silent frame ends the current chord. A roll without notes gives an empty piece.

        Args:
            roll (PianoRoll): The piano roll representation.
            title (str): The title of the music piece.

        Returns:
            MusicPiece: An instance of MusicPiece created from the piano roll.
        """
        music_piece = cls(title=title)
        frame_duration = 1 / roll.frame_rate
        onset_frames = roll.transposed_onsets

        current: TimedChord | None = None
        for index, column in enumerate(roll.transposed_roll):
            chord = tuple(pitch for pitch, is_on in enumerate(column) if is_on)
            struck_again = onset_frames is not None and any(
                onset_frames[index][pitch] for pitch in chord
            )
            if current is not None and chord == current.chord and not struck_again:
                current.duration += frame_duration
                continue
            if current is not None:
                music_piece.add_timed_chord(current)
            current = (
                TimedChord(chord=chord, start_time=index * frame_duration, duration=frame_duration)
                if chord
                else None
            )

        if current is not None:
            music_piece.add_timed_chord(current)

        return music_piece

    @classmethod
    def from_midi(cls, midi_path: Path, fs: int = 20) -> "MusicPiece":
        """Creates a MusicPiece object from a MIDI file.

        Args:
            midi_file (Path): The path to the MIDI file.
            fs (int): The frame rate.

        Returns:
            MusicPiece: An instance of MusicPiece created from the MIDI file.
        """
        # Create a piano roll from the MIDI file
        piano_roll = PianoRoll.from_midi(midi_path, fs=fs)
        # Convert the piano roll to timed chords
        return cls.from_roll(piano_roll, title=midi_path.stem)

    def __str__(self) -> str:
        """Returns a string representation of the music piece."""
        return f"MusicPiece(title={self.__title})"

    def __repr__(self) -> str:
        """Returns a string representation of the music piece."""
        return f"MusicPiece(title={self.__title!r})"

    @property
    def title(self) -> str:
        """Returns the title of the music piece."""
        return self.__title

    @property
    def timed_chords(self) -> list[TimedChord]:
        """Returns the timed chords of the music piece."""
        return self.__timed_chords

    def add_timed_chord(self, timed_chord: TimedChord) -> None:
        """Adds a timed chord to the music piece."""
        self.__timed_chords.append(timed_chord)
