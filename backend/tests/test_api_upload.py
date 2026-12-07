"""MIDI upload and lookup confinement (ticket T03 of epic api-error-handling).

Both /upload and /midi2optimalPositions accept only a plain MIDI file name (one path
component, `.mid` or `.midi` in any letter case). Unsafe names answer 400, a valid but
absent name answers 404, an upload above api.MAX_UPLOAD_SIZE_BYTES answers 413 and
nothing is ever written outside the upload folder.
"""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from httpx import Response

from backend.src.api import api

MIDI_SAMPLES_DIR = Path(__file__).parents[1] / "assets" / "midi_files"
PLAYABLE_SAMPLE = MIDI_SAMPLES_DIR / "test_sample4.mid"
SAMPLE_BYTES = PLAYABLE_SAMPLE.read_bytes()

ACCEPTED_NAMES = ["song.mid", "song.MID", "song.midi", "song.MiDi", "my song (v2).mid"]

# Names rejected on every OS (the check must not depend on the host pathlib flavour).
REJECTED_NAMES = [
    "../evil.mid",
    "..\\evil.mid",
    "sub/evil.mid",
    "sub\\evil.mid",
    "C:evil.mid",
    "..",
    ".mid",
    "song.txt",
    "song.mid.txt",
    "song",
    # characters Windows refuses in a file name
    "a?.mid",
    "a*.mid",
    "a<b.mid",
    "a>b.mid",
    "a|b.mid",
    # longer than 255 bytes
    "x" * 300 + ".mid",
    # Windows device names, whatever the extension or trailing spaces
    "CON.mid",
    "nul.midi",
    "AUX.backup.mid",
    "COM1.mid",
    "LPT9.mid",
    "CONIN$.mid",
    "CON .mid",
]

# Names that cannot travel in a multipart filename header unchanged (quote, control
# characters): checked through the JSON endpoint, which uses the same helper.
REJECTED_JSON_ONLY_NAMES = ['a"b.mid', "tab\t.mid", "nul\0.mid", "line\nfeed.mid"]


def _snapshot(root: Path) -> set[Path]:
    """Every file and directory under root, relative to it."""
    return {path.relative_to(root) for path in root.rglob("*")}


def _upload(client: TestClient, name: str, content: bytes = SAMPLE_BYTES) -> Response:
    return client.post("/upload", files={"file": (name, content, "audio/midi")})


def _compute(client: TestClient, name: str) -> Response:
    return client.post(
        "/midi2optimalPositions",
        json={"midi_file_name": name, "instrument_name": "Guitar"},
    )


def _assert_detail(response: Response, status: int) -> None:
    assert response.status_code == status
    body = response.json()
    assert set(body) == {"detail"}
    assert isinstance(body["detail"], str)
    assert body["detail"].strip()


# POST /upload, accepted names


@pytest.mark.parametrize("name", ACCEPTED_NAMES)
def test_upload_accepted_name_stored_verbatim(
    client: TestClient, upload_dir: Path, tmp_path: Path, name: str
) -> None:
    """A plain MIDI name is stored under exactly that name, byte-identical."""
    before = _snapshot(tmp_path)
    response = _upload(client, name)
    assert response.status_code == 200
    assert response.json() == {"info": f"file '{name}' saved"}
    assert (upload_dir / name).read_bytes() == SAMPLE_BYTES
    assert _snapshot(tmp_path) - before == {Path("midi") / name}


# POST /upload, rejected names


@pytest.mark.parametrize("name", REJECTED_NAMES)
def test_upload_unsafe_name_rejected(
    client: TestClient, upload_dir: Path, tmp_path: Path, name: str
) -> None:
    """Unsafe names or extensions are a 400 and nothing is written anywhere."""
    before = _snapshot(tmp_path)
    response = _upload(client, name)
    _assert_detail(response, 400)
    assert _snapshot(tmp_path) == before
    assert not list(upload_dir.iterdir())


def test_upload_parent_traversal_does_not_escape(
    client: TestClient, upload_dir: Path, tmp_path: Path
) -> None:
    """`../evil.mid` is refused and the file does not appear next to the upload folder."""
    response = _upload(client, "../evil.mid")
    assert response.status_code == 400
    assert not (tmp_path / "evil.mid").exists()
    assert not (upload_dir.parent / "evil.mid").exists()


@pytest.mark.parametrize("name", ["C:\\evil.mid", "\\\\server\\share\\evil.mid"])
def test_upload_windows_absolute_path_is_reduced_to_its_basename(
    client: TestClient, upload_dir: Path, tmp_path: Path, name: str
) -> None:
    """`C:\\evil.mid` and UNC names never reach the endpoint as sent.

    python-multipart keeps only the part after the last backslash of a filename that starts
    like a Windows drive or UNC path (an old IE6 workaround), so the endpoint receives
    `evil.mid`
    and stores it inside the upload folder. The JSON endpoint gets the raw name and
    rejects it (see test_compute_unsafe_name_rejected).
    """
    before = _snapshot(tmp_path)
    response = _upload(client, name)
    assert response.status_code == 200
    assert _snapshot(tmp_path) - before == {Path("midi") / "evil.mid"}
    assert (upload_dir / "evil.mid").read_bytes() == SAMPLE_BYTES


def test_upload_absolute_posix_path_rejected(
    client: TestClient, upload_dir: Path, tmp_path: Path
) -> None:
    """An absolute path would replace the base path under pathlib: it must be refused."""
    target = tmp_path / "abs.mid"
    response = _upload(client, target.as_posix())
    assert response.status_code == 400
    assert not target.exists()
    assert not list(upload_dir.iterdir())


@pytest.mark.usefixtures("upload_dir")
def test_upload_missing_filename_is_client_error(client: TestClient, tmp_path: Path) -> None:
    """An empty filename is a 422: the multipart layer does not see a file part at all."""
    before = _snapshot(tmp_path)
    response = _upload(client, "")
    assert response.status_code == 422
    assert _snapshot(tmp_path) == before


# POST /upload, size cap


def test_max_upload_size_is_5_mb() -> None:
    """The cap is a named int constant of 5 MB."""
    assert api.MAX_UPLOAD_SIZE_BYTES == 5 * 1024 * 1024


def test_upload_over_cap_rejected(client: TestClient, upload_dir: Path, tmp_path: Path) -> None:
    """One byte over the cap is a 413 and no file is written."""
    before = _snapshot(tmp_path)
    response = _upload(client, "big.mid", b"\0" * (api.MAX_UPLOAD_SIZE_BYTES + 1))
    _assert_detail(response, 413)
    assert not (upload_dir / "big.mid").exists()
    assert _snapshot(tmp_path) == before


def test_upload_exactly_at_cap_accepted(client: TestClient, upload_dir: Path) -> None:
    """The cap is inclusive: exactly 5 MB is stored."""
    response = _upload(client, "edge.mid", b"\0" * api.MAX_UPLOAD_SIZE_BYTES)
    assert response.status_code == 200
    assert (upload_dir / "edge.mid").stat().st_size == api.MAX_UPLOAD_SIZE_BYTES


# POST /midi2optimalPositions


@pytest.mark.parametrize(
    "name",
    [
        "../../backend/assets/midi_files/test_sample1.mid",
        "..\\secret.mid",
        "sub/evil.mid",
        "C:\\evil.mid",
        "..",
        "song.txt",
    ],
)
@pytest.mark.usefixtures("upload_dir")
def test_compute_unsafe_name_rejected(client: TestClient, name: str) -> None:
    """Unsafe names are a 400, never a read outside the upload folder."""
    _assert_detail(_compute(client, name), 400)


@pytest.mark.parametrize("name", REJECTED_JSON_ONLY_NAMES)
@pytest.mark.usefixtures("upload_dir")
def test_compute_name_with_forbidden_character_rejected(client: TestClient, name: str) -> None:
    """A quote or a control character in the name is a 400."""
    _assert_detail(_compute(client, name), 400)


def test_compute_symlink_leaving_upload_folder_rejected(
    client: TestClient, upload_dir: Path
) -> None:
    """A symlink in the upload folder pointing outside it is refused (defence in depth)."""
    outside = upload_dir.parent / "outside.mid"
    outside.write_bytes(SAMPLE_BYTES)
    link = upload_dir / "link.mid"
    try:
        link.symlink_to(outside)
    except OSError:
        pytest.skip("creating symlinks needs a privilege this account does not have")
    _assert_detail(_compute(client, "link.mid"), 400)


def test_compute_absolute_path_rejected(client: TestClient, upload_dir: Path) -> None:
    """An existing file addressed by absolute path is a 400, not read."""
    outside = upload_dir.parent / "outside.mid"
    outside.write_bytes(SAMPLE_BYTES)
    _assert_detail(_compute(client, outside.as_posix()), 400)


@pytest.mark.usefixtures("upload_dir")
def test_compute_valid_absent_name_is_404(client: TestClient) -> None:
    """A valid name that was never uploaded stays a 404 (not turned into a 400)."""
    _assert_detail(_compute(client, "nope.mid"), 404)


# Upload then compute


@pytest.mark.parametrize("name", ["song.mid", "song.MID", "song.midi"])
@pytest.mark.usefixtures("upload_dir")
def test_upload_then_compute_round_trip(client: TestClient, name: str) -> None:
    """A file uploaded under a name is found again under exactly the same name."""
    assert _upload(client, name).status_code == 200
    response = _compute(client, name)
    assert response.status_code == 200
    body = response.json()
    assert isinstance(body, dict)
    assert body
