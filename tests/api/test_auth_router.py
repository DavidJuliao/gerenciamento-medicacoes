from fastapi.testclient import TestClient

from app.core.config import Settings
from app.core.security import create_access_token


def test_register_returns_201_viewer(client: TestClient) -> None:
    response = client.post(
        "/auth/register", json={"email": "a@b.com", "password": "segredo123"}
    )

    assert response.status_code == 201
    assert response.json()["role"] == "VIEWER"


def test_login_returns_tokens(client: TestClient) -> None:
    client.post("/auth/register", json={"email": "a@b.com", "password": "segredo123"})

    response = client.post(
        "/auth/login", json={"email": "a@b.com", "password": "segredo123"}
    )

    assert response.status_code == 200
    body = response.json()
    assert body["access_token"] and body["refresh_token"]


def test_login_wrong_password_returns_401(client: TestClient) -> None:
    client.post("/auth/register", json={"email": "a@b.com", "password": "segredo123"})

    response = client.post(
        "/auth/login", json={"email": "a@b.com", "password": "errada9999"}
    )

    assert response.status_code == 401


def test_get_current_user_rejects_non_uuid_sub_with_401(
    client: TestClient, context: dict[str, object]
) -> None:
    """Um token validamente assinado, mas com `sub` que não é UUID, deve
    resultar em 401 (AuthError), não em 500 (ValueError não tratado)."""
    settings = context["settings"]
    assert isinstance(settings, Settings)
    token = create_access_token(
        subject="nao-e-um-uuid", role="VIEWER", settings=settings
    )

    response = client.get(
        "/medications", headers={"Authorization": f"Bearer {token}"}
    )

    assert response.status_code == 401
