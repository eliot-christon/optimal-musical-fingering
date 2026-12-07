"""
This module retrieves optimal finger positions for given music piece and instrument.
"""

from pathlib import Path

from backend.src.instruments.neck_instrument import NeckInstrument
from backend.src.music_piece.arrangement.neck_arrangement import (
    NeckArrangement,
    neck_arrangement_with_adjustments,
)
from backend.src.music_piece.music_piece import MusicPiece
from backend.src.positions.neck_position import NeckPosition


def midi2optimal_positions(
    midi_file_path: Path, instrument: NeckInstrument, midi_frame_rate: int = 20
) -> list[NeckPosition]:
    """
    This function takes a MIDI file path and an instrument, and returns a list of optimal positions.

    Parameters:
        midi_file_path (Path): The path to the MIDI file.
        instrument (NeckInstrument): The instrument for which to find optimal positions.
        midi_frame_rate (int): Frames per second used to sample the MIDI file.

    Returns:
        List[NeckPosition]: A list of optimal finger positions for the music piece.

    Raises:
        As `midi2arrangement`.
    """
    return midi2arrangement(midi_file_path, instrument, midi_frame_rate).positions


def midi2arrangement(
    midi_file_path: Path, instrument: NeckInstrument, midi_frame_rate: int = 20
) -> NeckArrangement:
    """
    Arranges a MIDI file for the instrument: the optimal positions, one per chord, and the
    chords that were changed to make them playable (see `neck_arrangement_with_adjustments`).

    Parameters:
        midi_file_path (Path): The path to the MIDI file.
        instrument (NeckInstrument): The instrument for which to find optimal positions.
        midi_frame_rate (int): Frames per second used to sample the MIDI file.

    Raises:
        MidiFileError: if the file cannot be read as a MIDI file.
        ValueError: if the piece has no notes. Chords the instrument cannot play are
            reduced to a playable version and reported as adjustments, not rejected.
    """
    music_piece = MusicPiece.from_midi(midi_file_path, fs=midi_frame_rate)
    return neck_arrangement_with_adjustments(music_piece, instrument)
