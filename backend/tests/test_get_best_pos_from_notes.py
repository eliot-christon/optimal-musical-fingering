"""
This is the test suite for get_best_pos_from_notes, called directly as domain code.
"""

from backend.src.api.get_best_pos_from_notes import get_best_pos_from_notes
from backend.src.instruments.neck_instrument import Guitar
from backend.src.positions.neck_position import NeckPosition

C3_E3_G3_C4_E4 = [48, 52, 55, 60, 64]
# Open C as (string, fret) pairs: 5-3, 4-2, 3-0, 2-1, 1-0.
OPEN_C_PLACES = {(5, 3), (4, 2), (3, 0), (2, 1), (1, 0)}


def test_get_best_pos_from_notes_c_major_is_open_c() -> None:
    """The best Guitar position for C3 E3 G3 C4 E4 is the open C shape."""
    best = get_best_pos_from_notes(C3_E3_G3_C4_E4, Guitar())
    assert isinstance(best, NeckPosition)
    # Compared as a set: placement order and fingering are not part of the contract.
    assert set(zip(best.strings, best.frets, strict=True)) == OPEN_C_PLACES
