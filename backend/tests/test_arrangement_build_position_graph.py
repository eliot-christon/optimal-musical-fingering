"""
This is the test suite for the build_position_graph function of the musical arrangements.
"""

import pytest

from backend.src.instruments.neck_instrument import Guitar
from backend.src.music_piece.arrangement.build_position_graph import (
    PositionGraph,
    build_position_graph,
)
from backend.src.music_piece.arrangement.dijkstra import dijkstra
from backend.src.music_piece.arrangement.neck_arrangement import neck_arrangement
from backend.src.music_piece.music_piece import MusicPiece
from backend.src.music_piece.timed_chord import TimedChord

test_piece = MusicPiece()
test_piece.add_timed_chord(TimedChord(chord=(48, 52, 55), start_time=0.0, duration=1.0))  # C major
test_piece.add_timed_chord(TimedChord(chord=(47, 52, 55), start_time=1.0, duration=1.0))  # E minor
test_piece.add_timed_chord(TimedChord(chord=(52, 57, 61), start_time=3.0, duration=0.8))  # A major

E2 = 40
A2 = 45
LONG_PIECE_LENGTH = 10_001  # one past the old fixed coefficient of 10,000
ALTERNATING_PIECE_LENGTH = 12_000
START_AND_TERMINAL_NODES = 2
SHORT_PIECE_TIME_INDEX_COEF = 10_000


def _piece_of_single_notes(notes: list[int]) -> MusicPiece:
    """Builds a piece with one single-note chord per entry of `notes`."""
    piece = MusicPiece()
    for index, note in enumerate(notes):
        piece.add_timed_chord(TimedChord(chord=(note,), start_time=index * 0.1, duration=0.1))
    return piece


@pytest.fixture(scope="module", name="long_piece")
def fixture_long_piece() -> MusicPiece:
    """10,001 chords of E2 (one valid position on Guitar)."""
    return _piece_of_single_notes([E2] * LONG_PIECE_LENGTH)


@pytest.fixture(scope="module", name="long_piece_graph")
def fixture_long_piece_graph(long_piece: MusicPiece) -> PositionGraph:
    """Position graph of the long piece, built once."""
    return build_position_graph(long_piece, Guitar())


@pytest.fixture(scope="module", name="alternating_piece")
def fixture_alternating_piece() -> MusicPiece:
    """12,000 chords alternating E2 and A2."""
    return _piece_of_single_notes([E2, A2] * (ALTERNATING_PIECE_LENGTH // 2))


def _count_valid_positions(note: int) -> int:
    """Number of valid Guitar positions for a single note."""
    guitar = Guitar()
    return len([p for p in guitar.possible_positions([note]) if guitar.is_valid_position(p)])


def test_long_piece_decodes_to_correct_positions(long_piece: MusicPiece) -> None:
    """Every one of the 10,001 E2 chords decodes to open string 6, finger 0."""
    positions = neck_arrangement(long_piece, Guitar())
    assert len(positions) == LONG_PIECE_LENGTH
    wrong = [
        index
        for index, pos in enumerate(positions)
        if (list(pos.strings), list(pos.frets), list(pos.fingers)) != ([6], [0], [0])
    ]
    assert wrong == []


def test_long_piece_node_count(long_piece_graph: PositionGraph) -> None:
    """One node per chord (E2 has one valid position) plus start and terminal."""
    assert _count_valid_positions(E2) == 1
    assert len(long_piece_graph.graph.nodes) == LONG_PIECE_LENGTH + START_AND_TERMINAL_NODES
    assert len(long_piece_graph.graph.nodes) == 10_003


def test_alternating_piece_overwrites_no_node(alternating_piece: MusicPiece) -> None:
    """Node count is the sum of valid positions over all chords, plus start and terminal."""
    half = ALTERNATING_PIECE_LENGTH // 2
    expected = half * _count_valid_positions(E2) + half * _count_valid_positions(A2)
    expected += START_AND_TERMINAL_NODES
    position_graph = build_position_graph(alternating_piece, Guitar())
    assert len(position_graph.graph.nodes) == expected


def test_short_piece_keeps_time_index_coef() -> None:
    """Pieces under 10,000 chords keep the historical coefficient (raw IDs unchanged)."""
    assert build_position_graph(test_piece, Guitar()).time_index_coef == SHORT_PIECE_TIME_INDEX_COEF


def test_long_piece_time_index_coef_exceeds_last_time_index(
    long_piece_graph: PositionGraph,
) -> None:
    """The coefficient is larger than any time index, so time never overflows into the code."""
    assert long_piece_graph.time_index_coef > LONG_PIECE_LENGTH - 1


def test_build_position_graph() -> None:
    """Test that the position graph is built correctly."""
    guitar = Guitar()
    position_graph = build_position_graph(test_piece, guitar)
    graph = position_graph.graph

    # Check that nodes are created
    assert len(graph.nodes) >= len(test_piece.timed_chords)

    # Check that edges are created
    total_edges = sum(len(node.edges) for node in graph.nodes.values())
    assert total_edges > 0

    # Check that all nodes correspond to valid positions
    for node_id, node in graph.nodes.items():
        assert isinstance(node_id, int)
        assert isinstance(node.cost, float)
        for edge in node.edges:
            assert isinstance(edge.to_node.id, int)
            assert isinstance(edge.cost, float)

    # Check the number of edges
    valid_positions = []
    for timed_chord in test_piece.timed_chords:
        notes = list(timed_chord.chord)
        possible_positions = guitar.possible_positions(notes)
        valid_positions.append(
            len([pos for pos in possible_positions if guitar.is_valid_position(pos)])
        )
    expected_edges = valid_positions[0] + valid_positions[-1]  # edges from start and to terminal
    print(valid_positions)
    for i in range(len(valid_positions) - 1):
        expected_edges += valid_positions[i] * valid_positions[i + 1]
    assert total_edges == expected_edges


def test_dijkstra_on_position_graph() -> None:
    """Test that Dijkstra's algorithm works on the position graph."""
    guitar = Guitar()
    position_graph = build_position_graph(test_piece, guitar)
    graph = position_graph.graph
    time_index_coef = position_graph.time_index_coef

    # Run Dijkstra's algorithm from the first node
    start_node_id = position_graph.start_node_id
    terminal_node_id = position_graph.terminal_node_id
    result = dijkstra(graph, start_node_id)

    # Check that distances are computed
    assert start_node_id in result.distances
    for node_id in graph.nodes:
        assert node_id in result.distances
        assert isinstance(result.distances[node_id], float)

    # Check that paths are computed
    for node_id in graph.nodes:
        path = result.get_path(node_id)
        assert isinstance(path, list)
        if node_id == start_node_id:
            assert path == [start_node_id]
        elif result.distances[node_id] < float("inf"):
            assert path[0] == start_node_id
            assert path[-1] == node_id

    assert result.get_path(terminal_node_id) == [
        start_node_id,
        time_index_coef * 300040235034,
        time_index_coef * 300050224023 + 1,
        time_index_coef * 402130212021 + 2,
        terminal_node_id,
    ]


def test_build_position_graph_has_no_negative_node_cost() -> None:
    """A piece with the all-open chord G-B-E gives a graph with no negative node cost."""
    piece = MusicPiece()
    piece.add_timed_chord(TimedChord(chord=(55, 59, 64), start_time=0.0, duration=1.0))
    position_graph = build_position_graph(piece, Guitar())
    assert len(position_graph.graph.nodes) > 0
    for node_id, node in position_graph.graph.nodes.items():
        assert node.cost >= 0, f"node {node_id} has cost {node.cost}"
