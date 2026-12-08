import base64
import re

import pytest

from app import create_app


@pytest.fixture
def app(monkeypatch):
    monkeypatch.setattr("app.routes.config.ADMIN_PASSWORD", "test-admin-password")
    return create_app(
        {
            "TESTING": True,
            "SECRET_KEY": "test-secret-key",
        }
    )


@pytest.fixture
def client(app):
    return app.test_client()


def admin_headers():
    credentials = base64.b64encode(b"admin:test-admin-password").decode("ascii")
    return {"Authorization": f"Basic {credentials}"}


def csrf_token(client):
    response = client.get("/")
    assert response.status_code == 200
    html = response.get_data(as_text=True)
    match = re.search(r'<meta name="csrf-token" content="([^"]+)"', html)
    assert match
    return match.group(1)


def test_endpoints_are_public_and_auth_pages_are_removed(client):
    assert client.get("/").status_code == 200
    assert client.get("/api/v1/meta").status_code == 200
    assert client.get("/api/v1/kpis").status_code == 200
    assert client.get("/login").status_code == 404
    assert client.get("/register").status_code == 404
    assert client.post("/logout").status_code == 404


def test_analytics_and_csrf_protected_api(client):
    token = csrf_token(client)
    assert client.post("/api/v1/assistant/chat", json={"question": "test"}).status_code == 400
    for url in [
        "/api/v1/finance/pnl?level=quarter",
        "/api/v1/sales/trends",
        "/api/v1/products/performance",
        "/api/v1/sales/branches",
        "/api/v1/forecast?horizon=7",
        "/api/v1/anomalies",
        "/api/v1/inventory/risk",
        "/api/v1/reports/export?type=pnl&format=csv",
        "/api/v1/reports/export?type=pnl&format=xlsx",
        "/api/v1/reports/export?type=pnl&format=pdf",
    ]:
        response = client.get(url)
        assert response.status_code == 200, (url, response.data[:200])

    for question in [
        "Why did net profit fall last month?",
        "lowest margin products",
        "forecast next week",
        "unusual days",
        "which items may run out of stock",
        "compare this quarter with last year",
    ]:
        response = client.post(
            "/api/v1/assistant/chat",
            json={"question": question},
            headers={"X-CSRFToken": token},
        )
        assert response.status_code == 200
        result = response.get_json()
        assert result["answer"] and result["tool"], question


def test_assistant_answers_general_questions(client, monkeypatch):
    token = csrf_token(client)
    monkeypatch.setattr("analytics.assistant._llm_chat", lambda question: f"Answer: {question}")

    response = client.post(
        "/api/v1/assistant/chat",
        json={"question": "How does compound interest work?"},
        headers={"X-CSRFToken": token},
    )

    assert response.status_code == 200
    result = response.get_json()
    assert result["answer"] == "Answer: How does compound interest work?"
    assert result["tool"] == "general_chat"
    assert result["llm_used"] is True
    assert result["evidence"] == {}


def test_csv_manager_requires_admin_password(client):
    assert client.get("/api/v1/csv").status_code == 401
    response = client.get("/api/v1/csv", headers=admin_headers())
    assert response.status_code == 200

    assert client.get("/api/v1/csv/nope", headers=admin_headers()).status_code == 404


def test_csv_manager_is_disabled_without_admin_password(app, client, monkeypatch):
    monkeypatch.setattr("app.routes.config.ADMIN_PASSWORD", "")

    response = client.get("/api/v1/csv")

    assert response.status_code == 503
    assert b"EBIAS_ADMIN_PASSWORD" in response.data
