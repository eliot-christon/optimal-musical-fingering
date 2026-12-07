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
from backend.src.music_piece.arrangement.playable_reduction import ChordAdjustment
from backend.src.music_piece.piano_roll import MidiFileError
from backend.src.positions.neck_position import NeckPosition
from backend.src.utils.note2num import note2num
from backend.src.utils.num2note import num2note

from .get_all_pos_from_notes import get_all_pos_from_notes
from .get_best_pos_from_notes import get_best_pos_from_notes
from .midi2optimal_positions import midi2arrangement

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


# The frontend is served by this app on port 8000. Opening it as 127.0.0.1 while it calls
# localhost (or the reverse) is cross-origin, so both spellings are allowed. Any other
# page the user visits must not be able to read the API's responses.
CORS_ALLOWED_ORIGINS = ["http://localhost:8000", "http://127.0.0.1:8000"]

app = FastAPI()

# No allow_headers: Content-Type, the only header the frontend sets, is always allowed.
app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ALLOWED_ORIGINS,
    allow_credentials=False,  # the app uses no cookies or authentication
    allow_methods=["GET", "POST"],
)


@app.get("/", response_class=HTMLResponse)
def read_root() -> HTMLResponse:
    """Root endpoint for the API, returns the frontend HTML."""
    index_path = Path(__file__).parents[3] / "frontend" / "index.html"
    if index_path.exists():
        return HTMLResponse(content=index_path.read_text(encoding="utf-8"))
    return HTMLResponse(content="<h1>index.html not found</h1>")


ALLOWED_EXTENSIONS = (".mid", ".midi")
# Characters that could make a name leave the upload folder (path separators on any OS,
# the Windows drive and stream separator) or that Windows refuses in a file name.
# Control characters (code points below 32, NUL included) are rejected too.
FORBIDDEN_NAME_CHARACTERS = frozenset('/\\:<>"|?*')
MAX_FILE_NAME_BYTES = 255  # common limit of Windows and Linux file systems
# Windows device names: "NUL.mid" or "CON .mid" may address the device, not a file
WINDOWS_RESERVED_NAMES = frozenset(
    {"CON", "PRN", "AUX", "NUL", "CONIN$", "CONOUT$"}
    | {f"{device}{number}" for device in ("COM", "LPT") for number in range(1, 10)}
)
MAX_UPLOAD_SIZE_BYTES = 5 * 1024 * 1024  # inclusive cap, far above any realistic .mid file
MIDI_FILE_UPLOAD_FOLDER = Path(__file__).parents[3] / ".uploads" / "midi"
MIDI_FILE_UPLOAD_FOLDER.mkdir(parents=True, exist_ok=True)


def resolve_midi_path(file_name: str) -> Path:
    """Validate a client-supplied MIDI file name and return its path in the upload folder.

    The name must be a single plain file name with a `.mid` or `.midi` extension (any case),
    valid on Windows. The check does not depend on the host OS: slashes, backslashes, drive
    letters and Windows device names are always rejected.

    Raises:
        HTTPException: 400 if the name is empty, too long, contains a path component or a
            forbidden character, is a Windows device name, or has a wrong extension.
    """
    if not file_name:
        raise HTTPException(status_code=400, detail="No filename provided")
    if len(file_name.encode("utf-8")) > MAX_FILE_NAME_BYTES:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid file name: longer than {MAX_FILE_NAME_BYTES} bytes",
        )
    if any(
        char in FORBIDDEN_NAME_CHARACTERS or ord(char) < 32 for char in file_name
    ) or file_name in {".", ".."}:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid file name {file_name!r}: expected a plain file name, "
            'without path or any of the characters / \\ : < > " | ? *',
        )
    if file_name.split(".")[0].rstrip(" ").upper() in WINDOWS_RESERVED_NAMES:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid file name '{file_name}': reserved device name on Windows",
        )
    extension = next((ext for ext in ALLOWED_EXTENSIONS if file_name.lower().endswith(ext)), "")
    if not extension or len(file_name) == len(extension):
        raise HTTPException(
            status_code=400,
            detail=f"Invalid file name '{file_name}': expected a .mid or .midi file",
        )

    # Defence in depth: whatever the checks above missed, never leave the upload folder
    upload_folder = MIDI_FILE_UPLOAD_FOLDER.resolve()
    path = (upload_folder / file_name).resolve()
    if not path.is_relative_to(upload_folder) or path.parent != upload_folder:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid file name '{file_name}': outside the upload folder",
        )
    return path


@app.post("/upload")
async def upload_file(file: Annotated[UploadFile, File()]) -> dict:
    """Upload a MIDI file to the server, under exactly the name it was sent with."""
    path = resolve_midi_path(file.filename or "")
    content = await file.read(MAX_UPLOAD_SIZE_BYTES + 1)
    if len(content) > MAX_UPLOAD_SIZE_BYTES:
        raise HTTPException(
            status_code=413,
            detail=f"File '{file.filename}' is larger than "
            f"{MAX_UPLOAD_SIZE_BYTES // (1024 * 1024)} MB",
        )
    path.write_bytes(content)
    return {"info": f"file '{file.filename}' saved"}


def adjustment_to_json(adjustment: ChordAdjustment) -> dict:
    """The `adjustment` field of a position: the chord before and after, with note names."""
    return {
        "original": [num2note(note) for note in adjustment.original],
        "played": [num2note(note) for note in adjustment.played],
        "folded": [
            {"from": num2note(source), "to": num2note(target)}
            for source, target in adjustment.folded
        ],
        "dropped": [num2note(note) for note in adjustment.dropped],
    }


@app.post("/midi2optimalPositions")
def midi2optimal_positions_api(user_input: MidiOptimalPositionsInput) -> dict:
    """
    This function takes a MIDI file name and an instrument, and returns the optimal positions.

    The response maps each chord index ("0", "1", ...) to its position. When a chord had to
    be changed to be playable, its position also has an `adjustment` field:
    `{"original": [...], "played": [...], "folded": [{"from": ..., "to": ...}],
    "dropped": [...]}`, with note names such as "C#3". Other positions have no such field.
    """
    midi_file_path = resolve_midi_path(user_input.midi_file_name)
    if not midi_file_path.is_file():
        raise HTTPException(
            status_code=404, detail=f"MIDI file '{user_input.midi_file_name}' not found"
        )

    instrument = get_instrument(user_input.instrument_name)

    try:
        arrangement = midi2arrangement(
            midi_file_path, instrument, midi_frame_rate=user_input.midi_frame_rate
        )
    except MidiFileError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e)) from e

    response = {num: pos.to_json() for num, pos in enumerate(arrangement.positions)}
    for adjustment in arrangement.adjustments:
        response[adjustment.index]["adjustment"] = adjustment_to_json(adjustment)
    return response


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
