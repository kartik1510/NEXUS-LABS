"""Accounts, per-user ownership and history.

Every test here runs with ``ENABLE_AUTH`` on. The default app (accounts off) is covered by the
other API tests, and one test here pins that the old behaviour is unchanged.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app
from tests.api.helpers import API, BACKEND_RESUME, post_analysis
from tests.files import make_pdf

PASSWORD = "correct horse battery"


@pytest.fixture
def auth_settings(data_dir: Path) -> Settings:
    return Settings(
        _env_file=None,
        database_url="sqlite://",
        data_dir=data_dir,
        enable_auth=True,
        password_iterations=1_000,  # the real default is far higher; the tests only need speed
    )


@pytest.fixture
def auth_client(auth_settings: Settings) -> Iterator[TestClient]:
    app = create_app(auth_settings)
    with TestClient(app, raise_server_exceptions=False) as client:
        yield client


def register(client: TestClient, username: str = "jane") -> str:
    response = client.post(
        f"{API}/auth/register", json={"username": username, "password": PASSWORD}
    )
    assert response.status_code == 201, response.text
    return str(response.json()["token"])


def auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def analyse(client: TestClient, token: str) -> dict[str, object]:
    response = client.post(
        f"{API}/analyses",
        files={"resume": ("r.pdf", make_pdf([BACKEND_RESUME]), "application/pdf")},
        data={"job_id": "junior-backend-engineer"},
        headers=auth(token),
    )
    assert response.status_code == 200, response.text
    return dict(response.json())


def test_accounts_are_off_by_default(client: TestClient) -> None:
    response = client.get(f"{API}/auth/status")

    assert response.status_code == 200
    assert response.json() == {"enabled": False}


def test_accounts_can_be_switched_on(auth_client: TestClient) -> None:
    response = auth_client.get(f"{API}/auth/status")

    assert response.json() == {"enabled": True}


def test_registering_signs_you_in(auth_client: TestClient) -> None:
    response = auth_client.post(
        f"{API}/auth/register", json={"username": "jane", "password": PASSWORD}
    )

    assert response.status_code == 201
    body = response.json()
    assert body["username"] == "jane"
    assert body["token"]


def test_registering_a_taken_username_is_a_conflict(auth_client: TestClient) -> None:
    register(auth_client)

    response = auth_client.post(
        f"{API}/auth/register", json={"username": "jane", "password": PASSWORD}
    )

    assert response.status_code == 409
    assert response.json()["code"] == "conflict"


def test_a_short_password_is_refused(auth_client: TestClient) -> None:
    response = auth_client.post(
        f"{API}/auth/register", json={"username": "jane", "password": "short"}
    )

    assert response.status_code == 422
    assert response.json()["code"] == "invalid_request"


def test_signing_in_with_the_wrong_password_is_unauthorized(auth_client: TestClient) -> None:
    register(auth_client)

    response = auth_client.post(f"{API}/auth/login", json={"username": "jane", "password": "wrong"})

    assert response.status_code == 401
    assert response.json()["code"] == "unauthorized"


def test_signing_in_as_an_unknown_user_gives_the_same_answer(auth_client: TestClient) -> None:
    register(auth_client)

    wrong_password = auth_client.post(
        f"{API}/auth/login", json={"username": "jane", "password": "wrong"}
    )
    unknown_user = auth_client.post(
        f"{API}/auth/login", json={"username": "nobody", "password": PASSWORD}
    )

    # The same answer, so the endpoint cannot be used to find out which usernames exist.
    assert wrong_password.status_code == unknown_user.status_code == 401
    assert wrong_password.json() == unknown_user.json()


def test_who_am_i_answers_the_signed_in_user(auth_client: TestClient) -> None:
    token = register(auth_client)

    response = auth_client.get(f"{API}/auth/me", headers=auth(token))

    assert response.status_code == 200
    assert response.json() == {"username": "jane"}


def test_who_am_i_needs_a_session(auth_client: TestClient) -> None:
    response = auth_client.get(f"{API}/auth/me")

    assert response.status_code == 401
    assert response.json()["code"] == "unauthorized"


def test_analysing_needs_a_session_when_accounts_are_on(auth_client: TestClient) -> None:
    response = auth_client.post(
        f"{API}/analyses",
        files={"resume": ("r.pdf", make_pdf([BACKEND_RESUME]), "application/pdf")},
        data={"job_id": "junior-backend-engineer"},
    )

    assert response.status_code == 401
    assert response.json()["code"] == "unauthorized"


def test_a_result_belongs_to_the_person_who_made_it(auth_client: TestClient) -> None:
    token = register(auth_client)
    created = analyse(auth_client, token)

    response = auth_client.get(f"{API}/analyses/{created['id']}", headers=auth(token))

    assert response.status_code == 200
    assert response.json()["id"] == created["id"]


def test_another_user_cannot_read_somebody_elses_result(auth_client: TestClient) -> None:
    jane = register(auth_client, "jane")
    created = analyse(auth_client, jane)
    mallory = register(auth_client, "mallory")

    response = auth_client.get(f"{API}/analyses/{created['id']}", headers=auth(mallory))

    # Not "forbidden": that would confirm the id exists.
    assert response.status_code == 404
    assert response.json()["code"] == "not_found"


def test_another_user_cannot_delete_somebody_elses_result(auth_client: TestClient) -> None:
    jane = register(auth_client, "jane")
    created = analyse(auth_client, jane)
    mallory = register(auth_client, "mallory")

    response = auth_client.delete(f"{API}/analyses/{created['id']}", headers=auth(mallory))

    assert response.status_code == 404
    # Jane's result is still there.
    assert auth_client.get(f"{API}/analyses/{created['id']}", headers=auth(jane)).status_code == 200


def test_another_user_cannot_ask_what_if_for_somebody_elses_result(auth_client: TestClient) -> None:
    jane = register(auth_client, "jane")
    created = analyse(auth_client, jane)
    mallory = register(auth_client, "mallory")

    response = auth_client.get(
        f"{API}/analyses/{created['id']}/what-if",
        params={"add": "linux"},
        headers=auth(mallory),
    )

    assert response.status_code == 404


def test_another_user_cannot_download_somebody_elses_pdf(auth_client: TestClient) -> None:
    jane = register(auth_client, "jane")
    created = analyse(auth_client, jane)
    mallory = register(auth_client, "mallory")

    response = auth_client.get(f"{API}/analyses/{created['id']}/pdf", headers=auth(mallory))

    assert response.status_code == 404


def test_the_history_lists_only_your_own_results(auth_client: TestClient) -> None:
    jane = register(auth_client, "jane")
    mallory = register(auth_client, "mallory")
    janes_result = analyse(auth_client, jane)
    mallorys_result = analyse(auth_client, mallory)

    history = auth_client.get(f"{API}/analyses", headers=auth(jane)).json()

    assert [row["id"] for row in history] == [janes_result["id"]]
    assert mallorys_result["id"] not in {row["id"] for row in history}


def test_the_history_is_newest_first(auth_client: TestClient) -> None:
    token = register(auth_client)
    first = analyse(auth_client, token)
    second = analyse(auth_client, token)

    history = auth_client.get(f"{API}/analyses", headers=auth(token)).json()

    assert [row["id"] for row in history] == [second["id"], first["id"]]


def test_the_history_says_which_role_and_score_it_was(auth_client: TestClient) -> None:
    token = register(auth_client)
    created = analyse(auth_client, token)

    row = auth_client.get(f"{API}/analyses", headers=auth(token)).json()[0]

    assert row["job_id"] == "junior-backend-engineer"
    assert row["job_title"] == "Junior Backend Engineer"
    assert row["score"] == created["score"]
    assert row["id"] == created["id"]


def test_the_history_needs_a_session(auth_client: TestClient) -> None:
    response = auth_client.get(f"{API}/analyses")

    assert response.status_code == 401
    assert response.json()["code"] == "unauthorized"


def test_signing_out_ends_the_session(auth_client: TestClient) -> None:
    token = register(auth_client)
    created = analyse(auth_client, token)

    assert auth_client.post(f"{API}/auth/logout", headers=auth(token)).status_code == 204

    response = auth_client.get(f"{API}/analyses/{created['id']}", headers=auth(token))
    assert response.status_code == 401


def test_a_dead_token_is_unauthorized(auth_client: TestClient) -> None:
    response = auth_client.get(f"{API}/auth/me", headers=auth("not-a-real-token"))

    assert response.status_code == 401


def test_nothing_is_stored_without_a_session(auth_client: TestClient) -> None:
    register(auth_client)

    response = auth_client.post(
        f"{API}/analyses",
        files={"resume": ("r.pdf", make_pdf([BACKEND_RESUME]), "application/pdf")},
        data={"job_id": "junior-backend-engineer"},
    )

    assert response.status_code == 401


def test_the_old_behaviour_is_unchanged_when_accounts_are_off(client: TestClient) -> None:
    # No session, no accounts, and everything works exactly as before.
    created = post_analysis(client, make_pdf([BACKEND_RESUME])).json()

    assert client.get(f"{API}/analyses/{created['id']}").status_code == 200
    assert client.get(f"{API}/analyses").status_code == 401  # history needs accounts
    register_response = client.post(f"{API}/auth/register", json={"username": "j", "password": "x"})
    assert register_response.status_code == 404
