"""
This module provides functionality for arranging musical pieces.
The idea is to create a playable arrangement of a music piece
based on the positions available for a given neck instrument.
"""

from dataclasses import dataclass

from backend.src.instruments.neck_instrument import NeckInstrument
from backend.src.music_piece.arrangement.build_position_graph import build_position_graph
from backend.src.music_piece.arrangement.dijkstra import dijkstra
from backend.src.music_piece.arrangement.playable_reduction import (
    ChordAdjustment,
    VoicePriority,
    reduce_to_playable,
)
from backend.src.music_piece.music_piece import MusicPiece
from backend.src.positions.neck_position import NeckPosition


@dataclass(frozen=True)
class NeckArrangement:
    """An arranged piece: one position per chord, and the chords changed to be playable.

    `adjustments[k].index` is the index, in `positions`, of the position that plays the
    changed chord; chords without an adjustment are played as written.
    """

    positions: list[NeckPosition]
    adjustments: list[ChordAdjustment]


def neck_arrangement(
    music_piece: MusicPiece,
    instrument: NeckInstrument,
    priority: VoicePriority = VoicePriority.MELODY_FIRST,
) -> list[NeckPosition]:
    """Arranges the music piece for the specified instrument.
    Taking into account:
        - position cost
        - transition cost

    Chords the instrument cannot play are first replaced by a playable reduction (see
    `reduce_to_playable`, which keeps notes by `priority`), so there is one position per
    chord of the piece. To also know which chords were changed, and how, use
    `neck_arrangement_with_adjustments`.

    Raises:
        ValueError: as `neck_arrangement_with_adjustments`.
    """
    return neck_arrangement_with_adjustments(music_piece, instrument, priority).positions


def neck_arrangement_with_adjustments(
    music_piece: MusicPiece,
    instrument: NeckInstrument,
    priority: VoicePriority = VoicePriority.MELODY_FIRST,
) -> NeckArrangement:
    """Arranges the music piece and reports the chords changed to make it playable.

    This is the single entry point that builds the position graph, runs Dijkstra and
    decodes the chosen positions. Chords the instrument cannot play are first replaced by
    a playable reduction (see `reduce_to_playable`); each one is reported as a
    `ChordAdjustment` whose index is that of its position.

    Raises:
        ValueError: if the piece has no notes. Also, as safety nets that the reduction
            should make unreachable, if a chord still has no valid position or if no path
            joins the first chord to the last.
    """
    if not music_piece.timed_chords:
        msg = "The piece has no notes to arrange"
        raise ValueError(msg)

    playable_piece, adjustments = reduce_to_playable(music_piece, instrument, priority)
    position_graph = build_position_graph(playable_piece, instrument)
    graph = position_graph.graph
    errors = position_graph.error_messages
    start_node_id = position_graph.start_node_id
    terminal_node_id = position_graph.terminal_node_id

    if errors:
        raise ValueError(
            "Errors found during neck arrangement:\n\t" + "\n\t".join(errors.split("\n"))
        )

    result = dijkstra(graph, start_node_id)
    if terminal_node_id not in result.distances or result.distances[terminal_node_id] == float(
        "inf"
    ):
        msg = "No valid arrangement found from start to end."
        raise ValueError(msg)

    path_ids = result.get_path(terminal_node_id)
    positions = [
        NeckPosition.from_placement_code(node_id // position_graph.time_index_coef)
        for node_id in path_ids
        if node_id not in (start_node_id, terminal_node_id)
    ]
    return NeckArrangement(positions=positions, adjustments=adjustments)
