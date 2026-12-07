"""
This is the test suite for the NeckInstrument class.
"""

import itertools
from collections.abc import Callable

import pytest

from backend.src.instruments.neck_instrument import (
    Banjo,
    Bass,
    Guitar,
    Guitarlele,
    Mandolin,
    NeckInstrument,
    Ukulele,
)
from backend.src.positions.neck_position import NeckPosition
from backend.src.utils.note2num import note2num


def test_neck_instrument_default_initialization() -> None:
    """Test the default initialization of the NeckInstrument class."""
    instrument = NeckInstrument()
    assert instrument is not None
    assert instrument.open_strings is not None
    assert instrument.number_of_frets is not None
    assert instrument.fingers is not None
    assert instrument.name is not None
    assert instrument.family is not None
    assert instrument.description is not None
    assert isinstance(instrument.range, tuple) and len(instrument.range) == 2


random_neck_instrument_1 = NeckInstrument(
    open_strings=["E4", "A#2", "C3", "Gb3", "B4"],
    number_of_frets=6,
    fingers={0: "0", 1: "1", 2: "2", 3: "3"},
    name="Random Neck Instrument 1",
    description="A random neck instrument.",
)
guitar = Guitar()
banjo = Banjo()

neck_pos_1 = NeckPosition.from_strings_frets(fingers=[1, 2, 3], strings=[1, 2, 3], frets=[1, 2, 3])
neck_pos_2 = NeckPosition.from_strings_frets(fingers=[1, 2, 4], strings=[4, 5, 3], frets=[1, 2, 3])
neck_pos_3 = NeckPosition.from_strings_frets(
    fingers=[4, 3, 0, 0, 1, 2], strings=[1, 2, 3, 4, 5, 6], frets=[3, 3, 0, 0, 2, 3]
)
neck_pos_4 = NeckPosition.from_strings_frets(fingers=[2, 3, 4], strings=[1, 2, 3], frets=[1, 2, 3])

# Sample shapes for the skipped-strings penalty of position_cost (epic position-cost-order).
# All of them are valid on Guitar. Strings are numbered from 1 (high e) to 6 (low E).
C3_E3_G3_C4_E4 = [48, 52, 55, 60, 64]

# Open C (5-3, 4-2, 3-0, 2-1, 1-0), stored in string order and in fret order.
open_c_string_order = NeckPosition.from_strings_frets(
    fingers=[3, 2, 0, 1, 0], strings=[5, 4, 3, 2, 1], frets=[3, 2, 0, 1, 0]
)
open_c_fret_order = NeckPosition.from_strings_frets(
    fingers=[0, 0, 1, 2, 3], strings=[3, 1, 2, 4, 5], frets=[0, 0, 1, 2, 3]
)
# Fret-V barre on strings 2-6, stored in fret order (as possible_positions generates it).
barre_v_fret_order = NeckPosition.from_strings_frets(
    fingers=[1, 1, 1, 3, 4], strings=[4, 3, 2, 5, 6], frets=[5, 5, 5, 7, 8]
)
# C without the high e: the open string 3 sits between fretted strings.
c_without_high_e = NeckPosition.from_strings_frets(
    fingers=[3, 2, 0, 1], strings=[5, 4, 3, 2], frets=[3, 2, 0, 1]
)
# Fmaj7 on strings 6,4,3,2: string 5 is skipped, between the two lowest played strings.
fmaj7_skips_5 = NeckPosition.from_strings_frets(
    fingers=[1, 3, 2, 4], strings=[6, 4, 3, 2], frets=[1, 3, 2, 3]
)
# G on strings 6,4,2,1: two separate gaps (strings 5 and 3).
g_skips_5_and_3 = NeckPosition.from_strings_frets(
    fingers=[2, 0, 0, 3], strings=[6, 4, 2, 1], frets=[3, 0, 0, 3]
)
# G on strings 6,3,2,1: one run of two skipped strings (5 and 4).
g_skips_5_and_4 = NeckPosition.from_strings_frets(
    fingers=[2, 0, 0, 3], strings=[6, 3, 2, 1], frets=[3, 0, 0, 3]
)
# 3-placement shape on strings 6,4,3: under the 4-placement threshold.
three_notes_skips_5 = NeckPosition.from_strings_frets(
    fingers=[1, 3, 2], strings=[6, 4, 3], frets=[1, 3, 2]
)

OPEN_C_COST = 9.0
BARRE_V_COST = 21.5
GAP_PENALTY = 15  # Guitar().in_between_strings_cost, one penalty per run of skipped strings


def gap_contribution(position: NeckPosition) -> float:
    """Returns the part of Guitar().position_cost that comes from skipped strings.

    It is the cost on a stock Guitar minus the cost on a Guitar whose
    in_between_strings_cost is 0, so the other cost terms cancel out.
    """
    with_gaps = Guitar()
    without_gaps = Guitar()
    without_gaps.in_between_strings_cost = 0
    # An invalid position costs the same flat penalty on both, which would hide the gap term.
    assert with_gaps.is_valid_position(position), f"sample shape is not valid: {position!r}"
    return with_gaps.position_cost(position) - without_gaps.position_cost(position)


def test_neck_instrument_detail() -> None:
    """Test the details of the neck instruments."""
    detail_1 = random_neck_instrument_1.detail()
    assert isinstance(detail_1, dict)
    assert all(
        description_field in detail_1
        for description_field in [
            "description",
            "strings",
            "frets",
            "range",
        ]
    )


def test_neck_instrument_get_notes() -> None:
    """Test the get_notes method of the neck instruments."""
    assert guitar.get_notes(neck_pos_1) == ["F4", "C#4", "A#3"]
    assert guitar.get_notes(neck_pos_2) == ["D#3", "B2", "A#3"]
    assert guitar.get_notes(neck_pos_3) == ["G4", "D4", "G3", "D3", "B2", "G2"]
    assert banjo.get_notes(neck_pos_1) == ["D#4", "C#4", "A#3"]
    assert random_neck_instrument_1.get_notes(neck_pos_1) == ["F4", "C3", "D#3"]
    assert random_neck_instrument_1.get_notes(neck_pos_2) == [None, None, None]
    # None because the neck position is not valid for this instrument


def test_neck_instrument_is_valid_position() -> None:
    """Test the is_valid_position method of the neck instruments."""
    assert guitar.is_valid_position(neck_pos_1)
    assert guitar.is_valid_position(neck_pos_2)
    assert not banjo.is_valid_position(neck_pos_3)
    assert banjo.is_valid_position(neck_pos_1)
    assert random_neck_instrument_1.is_valid_position(neck_pos_1)
    assert not random_neck_instrument_1.is_valid_position(neck_pos_2)


def test_neck_instrument_default_fingering() -> None:
    """Test the default fingering of the neck instruments."""
    assert guitar.default_fingering(in_position=neck_pos_1) == neck_pos_1
    assert guitar.default_fingering(in_position=neck_pos_4) == neck_pos_1
    assert banjo.default_fingering(in_position=neck_pos_4) == neck_pos_1


def test_neck_instrument_position_cost() -> None:
    """Test the position cost of the neck instruments."""
    assert guitar.position_cost(neck_pos_4) > guitar.position_cost(neck_pos_1)
    assert guitar.position_cost(neck_pos_3) > guitar.position_cost(neck_pos_1)


def test_neck_instrument_possible_places_one_note() -> None:
    """Test the possible places for one note on the neck instruments."""
    assert guitar.possible_places_one_note(60) == [(2, 1), (3, 5), (4, 10)]
    assert not banjo.possible_places_one_note(100)


def test_neck_instrument_possible_positions() -> None:
    """Test the possible positions for notes on the neck instruments."""
    assert len(guitar.possible_positions([60])) > 3
    assert len(guitar.possible_positions([48, 50, 52])) > 0
    assert len(banjo.possible_positions([48, 50, 100])) == 0


# Storage orders under which the gap contribution must not change.
STORAGE_ORDERS = [
    pytest.param(lambda p: p, id="as_written"),
    pytest.param(NeckPosition.sort_by_fret, id="fret_order"),
    pytest.param(lambda p: p.sort_by_string(reverse=False), id="ascending_string_order"),
]


def test_position_cost_open_c_same_in_string_and_fret_order() -> None:
    """Open C costs the same whether stored in string order or in fret order."""
    assert guitar.position_cost(open_c_string_order) == pytest.approx(OPEN_C_COST)
    assert guitar.position_cost(open_c_fret_order) == pytest.approx(OPEN_C_COST)


def test_position_cost_barre_same_in_any_order() -> None:
    """The fret-V barre costs the same in fret order and after sort_by_string."""
    assert guitar.position_cost(barre_v_fret_order) == pytest.approx(BARRE_V_COST)
    assert guitar.position_cost(barre_v_fret_order.sort_by_string()) == pytest.approx(BARRE_V_COST)


@pytest.mark.parametrize(
    ("shape", "expected_cost"),
    [
        pytest.param(open_c_string_order, OPEN_C_COST, id="open_c"),
        pytest.param(barre_v_fret_order, BARRE_V_COST, id="barre_v"),
    ],
)
def test_position_cost_same_for_every_permutation(
    shape: NeckPosition, expected_cost: float
) -> None:
    """Every permutation of a shape's placements has the same position cost."""
    permutations = list(itertools.permutations(shape.finger_positions))
    assert len(permutations) == 120
    costs = [guitar.position_cost(NeckPosition(list(perm))) for perm in permutations]
    assert costs == [pytest.approx(expected_cost)] * len(permutations)


def test_position_cost_same_for_generated_candidates_in_any_order() -> None:
    """Each valid candidate for C3 E3 G3 C4 E4 costs the same in any string order."""
    candidates = [
        p for p in guitar.possible_positions(C3_E3_G3_C4_E4) if guitar.is_valid_position(p)
    ]
    assert candidates, "expected at least one valid candidate"
    for candidate in candidates:
        cost = guitar.position_cost(candidate)
        assert guitar.position_cost(candidate.sort_by_string()) == pytest.approx(cost), candidate
        assert guitar.position_cost(candidate.sort_by_string(reverse=False)) == pytest.approx(
            cost
        ), candidate


@pytest.mark.parametrize("reorder", STORAGE_ORDERS)
@pytest.mark.parametrize(
    "shape",
    [
        pytest.param(open_c_string_order, id="open_c"),
        # Q4: the open string 3 counts as played and fills the gap.
        pytest.param(c_without_high_e, id="c_without_high_e"),
    ],
)
def test_gap_contribution_contiguous_shape_is_zero(
    shape: NeckPosition, reorder: Callable[[NeckPosition], NeckPosition]
) -> None:
    """A shape on contiguous strings (open strings included) gets no gap penalty."""
    assert gap_contribution(reorder(shape)) == pytest.approx(0)


@pytest.mark.parametrize("reorder", STORAGE_ORDERS)
def test_gap_contribution_skip_between_two_lowest_strings(
    reorder: Callable[[NeckPosition], NeckPosition],
) -> None:
    """Fmaj7 on strings 6,4,3,2 is penalised once for the skipped string 5 (Q3)."""
    assert gap_contribution(reorder(fmaj7_skips_5)) == pytest.approx(GAP_PENALTY)


@pytest.mark.parametrize("reorder", STORAGE_ORDERS)
def test_gap_contribution_two_separate_gaps(
    reorder: Callable[[NeckPosition], NeckPosition],
) -> None:
    """G on strings 6,4,2,1 is penalised once for each of its two gaps."""
    assert gap_contribution(reorder(g_skips_5_and_3)) == pytest.approx(2 * GAP_PENALTY)


@pytest.mark.parametrize("reorder", STORAGE_ORDERS)
def test_gap_contribution_run_of_two_skipped_strings_is_one_gap(
    reorder: Callable[[NeckPosition], NeckPosition],
) -> None:
    """G on strings 6,3,2,1 skips strings 5 and 4: one run, so one penalty (Q1)."""
    assert gap_contribution(reorder(g_skips_5_and_4)) == pytest.approx(GAP_PENALTY)


@pytest.mark.parametrize("reorder", STORAGE_ORDERS)
def test_gap_contribution_under_four_placements_is_zero(
    reorder: Callable[[NeckPosition], NeckPosition],
) -> None:
    """A 3-placement shape on strings 6,4,3 gets no gap penalty (Q2 threshold)."""
    assert gap_contribution(reorder(three_notes_skips_5)) == pytest.approx(0)


# Samples for the all-open shapes (epic position-cost-order, T02).
open_g_b_e = NeckPosition.from_strings_frets(fingers=[0, 0, 0], strings=[3, 2, 1], frets=[0, 0, 0])
single_open_string = NeckPosition.from_strings_frets(fingers=[0], strings=[1], frets=[0])

# Transition costs measured before T02, which must not change.
OPEN_G_B_E_TO_OPEN_C_COST = 8.0
OPEN_C_TO_OPEN_G_B_E_COST = 2.0
OPEN_G_B_E_TO_ITSELF_COST = 2.0


def test_position_cost_all_open_three_strings_is_zero() -> None:
    """An all-open G-B-E shape on Guitar costs 0, not -1."""
    assert guitar.position_cost(open_g_b_e) == pytest.approx(0.0)


def test_position_cost_single_open_string_is_zero() -> None:
    """A single open string on Guitar costs 0, not -1."""
    assert guitar.position_cost(single_open_string) == pytest.approx(0.0)


@pytest.mark.parametrize(
    "instrument_class",
    [Guitar, Ukulele, Banjo, Bass, Mandolin, Guitarlele],
)
def test_position_cost_single_open_string_never_negative(
    instrument_class: type[NeckInstrument],
) -> None:
    """Every single open string costs at least 0 on every instrument profile."""
    instrument = instrument_class()
    assert len(instrument.open_strings) > 0
    for string in range(1, len(instrument.open_strings) + 1):
        shape = NeckPosition.from_strings_frets(fingers=[0], strings=[string], frets=[0])
        assert instrument.is_valid_position(shape), f"string {string} is not valid"
        assert instrument.position_cost(shape) >= 0, f"string {string}"


def test_position_cost_fretted_shapes_keep_their_cost() -> None:
    """Open C stays at 9.0 and the sorted fret-V barre at 21.5 (post-T01 values)."""
    assert guitar.position_cost(open_c_string_order) == pytest.approx(OPEN_C_COST)
    assert guitar.position_cost(barre_v_fret_order.sort_by_string()) == pytest.approx(BARRE_V_COST)


@pytest.mark.parametrize(
    ("from_shape", "to_shape", "expected_cost"),
    [
        pytest.param(open_g_b_e, open_c_string_order, OPEN_G_B_E_TO_OPEN_C_COST, id="gbe_to_c"),
        pytest.param(open_c_string_order, open_g_b_e, OPEN_C_TO_OPEN_G_B_E_COST, id="c_to_gbe"),
        pytest.param(open_g_b_e, open_g_b_e, OPEN_G_B_E_TO_ITSELF_COST, id="gbe_to_gbe"),
    ],
)
def test_transition_cost_with_all_open_shapes_unchanged(
    from_shape: NeckPosition, to_shape: NeckPosition, expected_cost: float
) -> None:
    """Transitions involving an all-open shape keep their pre-T02 cost."""
    assert guitar.transition_cost(from_shape, to_shape) == pytest.approx(expected_cost)


# Mandolin: 4 courses, one string index per course (epic mandolin-profile, T01).
mandolin = Mandolin()
MANDOLIN_OPEN_STRINGS = ["E5", "A4", "D4", "G3"]
G3_D4_B4 = [55, 62, 71]
D4_A4 = [62, 69]
MANDOLIN_OPEN_CHORD = [55, 62, 69, 76]
MANDOLIN_FIVE_NOTES = [55, 62, 69, 76, 83]


def valid_mandolin_positions(notes: list[int]) -> list[NeckPosition]:
    """Returns the valid mandolin positions generated for the given MIDI notes."""
    return [p for p in mandolin.possible_positions(notes) if mandolin.is_valid_position(p)]


def test_mandolin_tuning_and_order() -> None:
    """Mandolin has 4 strings, one per course, ordered high to low, with 18 frets."""
    detail = mandolin.detail()
    assert detail["strings"] == MANDOLIN_OPEN_STRINGS
    assert detail["frets"] == 18


def test_mandolin_range_is_g3_to_a_sharp_6() -> None:
    """Mandolin range spans G3 (55) to A#6 (94)."""
    assert mandolin.range == (55, 94)


def test_mandolin_one_placement_per_course() -> None:
    """A4 has exactly one placement on each of the three lowest courses."""
    assert mandolin.possible_places_one_note(note2num("A4")) == [(2, 0), (3, 7), (4, 14)]


def test_mandolin_g3_reachable_open() -> None:
    """G3 is reachable on the open lowest course."""
    assert (4, 0) in mandolin.possible_places_one_note(note2num("G3"))


def test_mandolin_c_sharp_4_reachable() -> None:
    """C#4 (between G3 and D4) has at least one placement."""
    assert mandolin.possible_places_one_note(note2num("C#4"))


def test_mandolin_below_g3_unplayable() -> None:
    """F#3 is below the lowest open string and has no placement."""
    assert not mandolin.possible_places_one_note(note2num("F#3"))


def test_mandolin_single_note_has_one_open_position() -> None:
    """Among the valid positions for A4, exactly one is fully open."""
    positions = valid_mandolin_positions([note2num("A4")])
    open_positions = [p for p in positions if all(fret == 0 for fret in p.frets)]
    assert len(open_positions) == 1


def test_mandolin_no_two_notes_on_one_course() -> None:
    """Every valid position of D4 + A4 uses distinct strings, all within 1..4."""
    positions = valid_mandolin_positions(D4_A4)
    assert positions
    for position in positions:
        assert len(set(position.strings)) == len(position.strings), position
        assert all(1 <= string <= 4 for string in position.strings), position


def test_mandolin_no_duplicate_fingerings() -> None:
    """G3 D4 B4 has valid positions that sound the notes and never repeat a fingering."""
    positions = valid_mandolin_positions(G3_D4_B4)
    assert positions
    seen = set()
    for position in positions:
        notes = mandolin.get_notes(position)
        sounded = [note2num(note) for note in notes if note is not None]
        assert len(sounded) == len(notes), position
        assert sorted(sounded) == sorted(G3_D4_B4), position
        ordered = position.sort_by_string()
        key = (tuple(ordered.strings), tuple(ordered.frets), tuple(ordered.fingers))
        assert key not in seen, f"duplicate fingering: {position!r}"
        seen.add(key)


def test_mandolin_four_note_open_chord_playable() -> None:
    """G3 D4 A4 E5 can be played all open on strings 1 to 4."""
    positions = valid_mandolin_positions(MANDOLIN_OPEN_CHORD)
    assert any(set(p.strings) == {1, 2, 3, 4} and all(f == 0 for f in p.frets) for p in positions)


def test_mandolin_five_note_chord_unplayable() -> None:
    """A mandolin has 4 courses, so a 5-note chord has no valid position."""
    assert valid_mandolin_positions(MANDOLIN_FIVE_NOTES) == []


def test_mandolin_string_beyond_fourth_rejected() -> None:
    """A placement on string 5 is invalid on the 4-string mandolin."""
    assert not mandolin.is_valid_position(
        NeckPosition.from_strings_frets(strings=[5], frets=[0], fingers=[0])
    )
