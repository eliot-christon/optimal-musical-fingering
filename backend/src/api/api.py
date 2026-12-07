"""
This module provides an API for interacting with musical instruments and their finger positions.
"""

from pathlib import Path
from typing import Annotated

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field

from backend.src.instruments.neck_instrument import (
    Banjo,
    Bass,
    Guitar,
    Guitarlele,
    Mandolin,
    NeckInstrument,
    Ukulele,
)
from backend.src.music_piece.piano_roll import MidiFileError
from backend.src.positions.neck_position import NeckPosition
from backend.src.utils.note2num import note2num

from .get_all_pos_from_notes import get_all_pos_from_notes
from .get_best_pos_from_notes import get_best_pos_from_notes
from .midi2optimal_positions import midi2optimal_positions

INSTRUMENT_CLASSES: dict[str, type[NeckInstrument]] = {
    "Guitar": Guitar,
    "Ukulele": Ukulele,
    "Banjo": Banjo,
    "Mandolin": Mandolin,
    "Bass": Bass,
    "Guitarlele": Guitarlele,
}


def get_instrument(instrument_name: str) -> NeckInstrument:
    """Build the instrument named `instrument_name`.

    Raises:
        HTTPException: 400 if the instrument name is unknown.
    """
    if instrument_name not in INSTRUMENT_CLASSES:
        raise HTTPException(
            status_code=400,
            detail=f"Unknown instrument '{instrument_name}'. "
            f"Available instruments: {', '.join(INSTRUMENT_CLASSES)}",
        )
    return INSTRUMENT_CLASSES[instrument_name]()


def parse_notes(notes: list[str]) -> list[int]:
    """Convert note names to MIDI numbers.

    Raises:
        HTTPException: 400 if the list is empty or a note is malformed or out of range.
    """
    if not notes:
        raise HTTPException(status_code=400, detail="The note list is empty")
    try:
        return [note2num(note) for note in notes]
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e


def no_position_error(notes: list[str], instrument_name: str) -> HTTPException:
    """Build the 422 error for valid notes that cannot be played on the instrument."""
    return HTTPException(
        status_code=422,
        detail=f"No playable position found for notes {', '.join(notes)} "
        f"on instrument '{instrument_name}'",
    )


class NoteInput(BaseModel):
    """This class represents the input for the getBestPosFromNotes API endpoint."""

    notes: list[str]
    instrument: str


class MidiOptimalPositionsInput(BaseModel):
    """This class represents the input for the midi2optimalPositions API endpoint."""

    midi_file_name: str
    instrument_name: str
    midi_frame_rate: int = Field(default=20, gt=0)


app = FastAPI()

# Allow CORS for all origins
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Allows all origins
    allow_credentials=True,
    allow_methods=["*"],  # Allows all methods
    allow_headers=["*"],  # Allows all headers
)


@app.get("/", response_class=HTMLResponse)
def read_root() -> HTMLResponse:
    """Root endpoint for the API, returns the frontend HTML."""
    index_path = Path(__file__).parents[3] / "frontend" / "index.html"
    if index_path.exists():
        return HTMLResponse(content=index_path.read_text(encoding="utf-8"))
    return HTMLResponse(content="<h1>index.html not found</h1>")


ALLOWED_EXTENSIONS = {".mid"}
MIDI_FILE_UPLOAD_FOLDER = Path(__file__).parents[3] / ".uploads" / "midi"
MIDI_FILE_UPLOAD_FOLDER.mkdir(parents=True, exist_ok=True)


def allowed_file(filename: str) -> bool:
    """Check if the file has an allowed extension."""
    return any(filename.endswith(ext) for ext in ALLOWED_EXTENSIONS)


@app.post("/upload")
async def upload_file(file: Annotated[UploadFile, File()]) -> dict:
    """Upload a MIDI file to the server."""
    if not file.filename:
        raise HTTPException(status_code=400, detail="No filename provided")
    if not allowed_file(file.filename):
        raise HTTPException(status_code=400, detail="Invalid file extension")
    with Path.open(MIDI_FILE_UPLOAD_FOLDER / file.filename, "wb") as f:  # pylint: disable=unspecified-encoding
        f.write(await file.read())
    return {"info": f"file '{file.filename}' saved"}


@app.post("/midi2optimalPositions")
def midi2optimal_positions_api(user_input: MidiOptimalPositionsInput) -> dict:
    """
    This function takes a MIDI file name and an instrument, and returns the optimal positions.
    """
    midi_file_path = MIDI_FILE_UPLOAD_FOLDER / user_input.midi_file_name
    if not midi_file_path.exists():
        raise HTTPException(
            status_code=404, detail=f"MIDI file '{user_input.midi_file_name}' not found"
        )

    instrument = get_instrument(user_input.instrument_name)

    try:
        optimal_positions = midi2optimal_positions(
            midi_file_path, instrument, midi_frame_rate=user_input.midi_frame_rate
        )
    except MidiFileError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e)) from e

    return {num: pos.to_json() for num, pos in enumerate(optimal_positions)}


@app.get("/getInstrumentDetails")
def get_instrument_details(instrument_name: str) -> dict:
    """
    Args:
        instrument (str): The instrument name

    Returns:
        dict: instrument details
    """
    return get_instrument(instrument_name).detail()


@app.post("/getBestPosFromNotes")
def get_best_pos_from_notes_api(note_input: NoteInput) -> dict:
    """
    This function takes a list of notes and an instrument and returns a position.

    Parameters:
        notes (List[str]): A list of notes.
        instrument (str): The name of the instrument.

    Returns:
        NPosition: The position to play the notes on the instrument.
    """
    instrument = get_instrument(note_input.instrument)
    notes_int = parse_notes(note_input.notes)

    position = get_best_pos_from_notes(notes_int, instrument)
    if not isinstance(position, NeckPosition):
        raise no_position_error(note_input.notes, note_input.instrument)
    return position.to_json()


@app.post("/getAllPosFromNotes")
def get_all_pos_from_notes_api(note_input: NoteInput) -> dict:
    """
    This function takes a list of notes and an instrument and returns all positions.

    Parameters:
        notes (List[str]): A list of notes.
        instrument (str): The name of the instrument.

    Returns:
        dict: A dictionary mapping positions to their costs.
    """
    instrument = get_instrument(note_input.instrument)
    notes_int = parse_notes(note_input.notes)

    positions_costs = get_all_pos_from_notes(notes_int, instrument)
    if isinstance(positions_costs, int):
        raise no_position_error(note_input.notes, note_input.instrument)

    return {num: (pos.to_json(), cost) for num, (pos, cost) in enumerate(positions_costs.items())}
