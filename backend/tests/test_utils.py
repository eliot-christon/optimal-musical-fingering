"""
This is the test suite for the utility functions of the musical instrument fingering application.
"""

import re

import pytest

from backend.src.utils import constants
from backend.src.utils.note2num import note2num
from backend.src.utils.num2note import num2note
from backend.src.utils.roman_numerals import convert_to_roman


def test_note2num_conversion() -> None:
    """Test the note to MIDI number conversion."""
    assert note2num("C4") == 60
    assert note2num("D#5") == 75
    assert note2num("B4") == 71


@pytest.mark.parametrize("note", ["H4", "c4", "C", "C#", "C4.5", "Cx4"])
def test_note2num_malformed_raises_value_error_naming_the_note(note: str) -> None:
    """A malformed note raises ValueError, and the message names the offending note."""
    with pytest.raises(ValueError, match=re.escape(note)):
        note2num(note)


def test_note2num_empty_raises_value_error() -> None:
    """An empty note raises ValueError saying it is empty."""
    with pytest.raises(ValueError, match="empty"):
        note2num("")


@pytest.mark.parametrize("note", ["Cb-1", "G#9"])
def test_note2num_out_of_range_raises_value_error(note: str) -> None:
    """A note outside the MIDI range (0-127) raises ValueError."""
    with pytest.raises(ValueError, match=re.escape(note)):
        note2num(note)


@pytest.mark.parametrize(
    ("note", "expected"),
    [("C4", 60), ("D#5", 75), ("B4", 71), ("Bb3", 58), ("C-1", 0), ("G9", 127)],
)
def test_note2num_valid_notes_unchanged(note: str, expected: int) -> None:
    """Valid notes convert exactly as before, including the MIDI range bounds."""
    assert note2num(note) == expected


def test_num2note_conversion() -> None:
    """Test the MIDI number to note conversion."""
    assert num2note(60) == "C4"
    assert num2note(75) == "D#5"
    assert num2note(59) == "B3"
    assert isinstance(num2note(constants.MAX_MIDI_NOTE), str)


def test_num2note_raises() -> None:
    """Test the MIDI number to note conversion raises errors."""
    with pytest.raises(ValueError):
        num2note(constants.MAX_MIDI_NOTE + 1)
    with pytest.raises(ValueError):
        num2note(-1)


def test_roman_numerals_conversion() -> None:
    """Test the conversion to Roman numerals."""
    assert convert_to_roman(0) == "-"
    assert convert_to_roman(1) == "I"
    assert convert_to_roman(4) == "IV"
    assert convert_to_roman(5) == "V"
    assert convert_to_roman(10) == "X"
    assert isinstance(convert_to_roman(constants.MAX_ROMAN_NUMERAL), str)


def test_roman_numerals_raises() -> None:
    """Test the conversion to Roman numerals raises errors."""
    with pytest.raises(ValueError):
        convert_to_roman(-1)
    with pytest.raises(ValueError):
        convert_to_roman(constants.MAX_ROMAN_NUMERAL + 1)


def test_constants_module() -> None:
    """Test the constants module."""
    assert hasattr(constants, "MAX_ROMAN_NUMERAL")
    assert hasattr(constants, "MIN_ROMAN_NUMERAL")
    assert hasattr(constants, "MAX_MIDI_NOTE")
    assert hasattr(constants, "MIN_MIDI_NOTE")
    assert hasattr(constants, "MAX_ROMAN_NUMERAL")
    assert hasattr(constants, "MIN_ROMAN_NUMERAL")
    assert hasattr(constants, "MAX_MIDI_NOTE")
    assert hasattr(constants, "MIN_MIDI_NOTE")
