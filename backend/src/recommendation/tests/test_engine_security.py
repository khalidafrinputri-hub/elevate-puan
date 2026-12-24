
from fastapi.testclient import TestClient

from app.main import app


client = TestClient(app)

TEST_TOKEN = "local-test-token-only"


def configure_security(monkeypatch):
    monkeypatch.setenv(
        "REQUIRE_ENGINE_TOKEN", "true"
    )
    monkeypatch.setenv(
        "ENGINE_TOKEN", TEST_TOKEN
    )
    monkeypatch.setenv(
        "ENABLE_SEMANTIC_EMBEDDING", "false"
    )


def test_health_remains_public(monkeypatch):
    configure_security(monkeypatch)

    response = client.get("/health")

    assert response.status_code == 200


def test_missing_token_rejected(monkeypatch):
    configure_security(monkeypatch)

    response = client.post(
        "/recommendations",
        json={},
    )

    assert response.status_code == 401


def test_invalid_token_rejected(monkeypatch):
    configure_security(monkeypatch)

    response = client.post(
        "/recommendations",
        headers={
            "X-Engine-Token": "wrong-token"
        },
        json={},
    )

    assert response.status_code == 401


def test_valid_token_accepted(monkeypatch):
    configure_security(monkeypatch)

    response = client.post(
        "/recommendations",
        headers={
            "X-Engine-Token": TEST_TOKEN
        },
        json={},
    )

    # Token diterima, tetapi payload kosong
    # ditolak oleh validasi request.
    assert response.status_code == 422


def test_missing_server_token(monkeypatch):
    configure_security(monkeypatch)

    monkeypatch.delenv(
        "ENGINE_TOKEN",
        raising=False,
    )

    response = client.post(
        "/recommendations",
        json={},
    )

    assert response.status_code == 503


def test_backward_compatibility(monkeypatch):
    monkeypatch.setenv(
        "REQUIRE_ENGINE_TOKEN", "false"
    )
    monkeypatch.delenv(
        "ENGINE_TOKEN",
        raising=False,
    )

    response = client.post(
        "/recommendations",
        json={},
    )

    assert response.status_code == 422
