"""CORS policy of the API (ticket T04 of epic api-error-handling).

Only the app's own origins (http://localhost:8000 and http://127.0.0.1:8000) may read
cross-origin responses. Credentials are never allowed.
"""

import pytest
from fastapi.testclient import TestClient

ALLOWED_ORIGINS = ["http://localhost:8000", "http://127.0.0.1:8000"]
FOREIGN_ORIGIN = "https://evil.example"
PREFLIGHT_HEADERS = {
    "Access-Control-Request-Method": "POST",
    "Access-Control-Request-Headers": "content-type",
}
INSTRUMENT_DETAILS = "/getInstrumentDetails"
GUITAR = {"instrument_name": "Guitar"}


@pytest.mark.parametrize("origin", ALLOWED_ORIGINS)
def test_preflight_allowed_origin(client: TestClient, origin: str) -> None:
    """A preflight from the app's own origin is accepted and echoes that origin."""
    response = client.options(
        "/getBestPosFromNotes", headers={"Origin": origin, **PREFLIGHT_HEADERS}
    )
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == origin
    assert response.headers.get("access-control-allow-credentials") != "true"


def test_preflight_foreign_origin_refused(client: TestClient) -> None:
    """A preflight from any other origin gets no allow-origin header (Starlette: 400)."""
    response = client.options(
        "/getBestPosFromNotes", headers={"Origin": FOREIGN_ORIGIN, **PREFLIGHT_HEADERS}
    )
    assert response.status_code == 400
    assert "access-control-allow-origin" not in response.headers


@pytest.mark.parametrize("method", ["PUT", "DELETE", "PATCH"])
def test_preflight_other_methods_refused(client: TestClient, method: str) -> None:
    """Only GET and POST are allowed cross-origin."""
    response = client.options(
        "/getBestPosFromNotes",
        headers={"Origin": ALLOWED_ORIGINS[0], "Access-Control-Request-Method": method},
    )
    assert response.status_code == 400


def test_simple_request_foreign_origin_has_no_allow_origin(client: TestClient) -> None:
    """The response is served, but a browser on another origin may not read it."""
    response = client.get(INSTRUMENT_DETAILS, params=GUITAR, headers={"Origin": FOREIGN_ORIGIN})
    assert "access-control-allow-origin" not in response.headers


def test_simple_request_allowed_origin(client: TestClient) -> None:
    """A simple request from the app's origin echoes it."""
    response = client.get(INSTRUMENT_DETAILS, params=GUITAR, headers={"Origin": ALLOWED_ORIGINS[0]})
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == ALLOWED_ORIGINS[0]


def test_request_without_origin_unchanged(client: TestClient) -> None:
    """Same-origin or non-browser requests (no Origin header) work as before."""
    response = client.get(INSTRUMENT_DETAILS, params=GUITAR)
    assert response.status_code == 200
    assert set(response.json()) == {"strings", "frets", "range", "description"}
    assert "access-control-allow-origin" not in response.headers
