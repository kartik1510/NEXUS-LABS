"""What a real browser needs from the account endpoints, and who may call which route."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.core.errors import STATUS_BY_CODE, TRANSPORT_STATUS
from tests.api.helpers import API, BACKEND_RESUME
from tests.api.test_auth import PASSWORD, auth, register
from tests.files import make_pdf

ORIGIN = "http://127.0.0.1:3000"


def preflight(client: TestClient, path: str, headers: str, origin: str = ORIGIN):  # type: ignore[no-untyped-def]
    return client.options(
        f"{API}{path}",
        headers={
            "Origin": origin,
            "Access-Control-Request-Method": "GET",
            "Access-Control-Request-Headers": headers,
        },
    )


def rank_roles(client: TestClient, headers: dict[str, str] | None = None):  # type: ignore[no-untyped-def]
    return client.post(
        f"{API}/analyses/rank-roles",
        files={"resume": ("r.pdf", make_pdf([BACKEND_RESUME]), "application/pdf")},
        headers=headers or {},
    )


# --- CORS: the web app sends Authorization once someone is signed in --------------------------


def test_a_browser_may_send_the_authorization_header(client: TestClient) -> None:
    response = preflight(client, "/auth/me", "authorization")

    assert response.status_code == 200
    allowed = response.headers["access-control-allow-headers"].lower()
    assert "authorization" in allowed


def test_a_browser_may_send_authorization_together_with_content_type(client: TestClient) -> None:
    assert preflight(client, "/analyses", "authorization,content-type").status_code == 200


def test_other_headers_are_still_not_allowed(client: TestClient) -> None:
    assert preflight(client, "/auth/me", "x-something-else").status_code == 400


def test_other_origins_are_still_not_allowed(client: TestClient) -> None:
    response = preflight(client, "/auth/me", "authorization", origin="http://evil.example")

    assert "access-control-allow-origin" not in response.headers


# --- rank-roles reads a resume, so it follows the same rule as analysing one ------------------


def test_ranking_roles_needs_a_session_when_accounts_are_on(auth_client: TestClient) -> None:
    response = rank_roles(auth_client)

    assert response.status_code == 401
    assert response.json()["code"] == "unauthorized"


def test_ranking_roles_works_with_a_session(auth_client: TestClient) -> None:
    token = register(auth_client)

    response = rank_roles(auth_client, auth(token))

    assert response.status_code == 200
    assert response.json()[0]["job_id"]


def test_ranking_roles_needs_no_session_when_accounts_are_off(client: TestClient) -> None:
    assert rank_roles(client).status_code == 200


# --- too many attempts -----------------------------------------------------------------------


def test_too_many_wrong_passwords_is_a_429_with_its_own_code(auth_client: TestClient) -> None:
    register(auth_client, "jane")
    for _ in range(5):
        auth_client.post(f"{API}/auth/login", json={"username": "jane", "password": "no good"})

    response = auth_client.post(
        f"{API}/auth/login", json={"username": "jane", "password": PASSWORD}
    )

    assert response.status_code == 429
    assert response.json()["code"] == "too_many_attempts"
    assert "jane" not in response.text


def test_the_new_code_is_a_transport_code_not_one_of_the_nine() -> None:
    assert TRANSPORT_STATUS["too_many_attempts"] == 429
    assert "too_many_attempts" not in STATUS_BY_CODE
