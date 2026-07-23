from fastapi.testclient import TestClient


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
