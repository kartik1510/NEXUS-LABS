"""GET /analyses/{id}/pdf: the downloadable copy of a result."""

from __future__ import annotations

import io

import pdfplumber
from fastapi.testclient import TestClient

from tests.api.helpers import API, BACKEND_RESUME, post_analysis
from tests.files import make_pdf


def text_of(pdf_bytes: bytes) -> str:
    with pdfplumber.open(io.BytesIO(pdf_bytes)) as pdf:
        return "\n".join(page.extract_text() or "" for page in pdf.pages)


def test_the_endpoint_returns_a_pdf_attachment(client: TestClient) -> None:
    created = post_analysis(client, make_pdf([BACKEND_RESUME])).json()

    response = client.get(f"{API}/analyses/{created['id']}/pdf")

    assert response.status_code == 200
    assert response.headers["content-type"] == "application/pdf"
    assert "attachment" in response.headers["content-disposition"]
    assert response.content.startswith(b"%PDF-")


def test_the_pdf_holds_this_result_and_not_another_one(client: TestClient) -> None:
    created = post_analysis(client, make_pdf([BACKEND_RESUME])).json()

    text = text_of(client.get(f"{API}/analyses/{created['id']}/pdf").content)

    assert "Junior Backend Engineer" in text
    assert "85" in text


def test_the_pdf_is_never_cached(client: TestClient) -> None:
    created = post_analysis(client, make_pdf([BACKEND_RESUME])).json()

    response = client.get(f"{API}/analyses/{created['id']}/pdf")

    assert response.headers["cache-control"] == "no-store"


def test_an_unknown_analysis_is_not_found(client: TestClient) -> None:
    response = client.get(f"{API}/analyses/11111111-1111-4111-8111-111111111111/pdf")

    assert response.status_code == 404
    assert response.json()["code"] == "not_found"


def test_a_malformed_id_is_not_found(client: TestClient) -> None:
    response = client.get(f"{API}/analyses/not-a-uuid/pdf")

    assert response.status_code == 404
    assert response.json()["code"] == "not_found"
