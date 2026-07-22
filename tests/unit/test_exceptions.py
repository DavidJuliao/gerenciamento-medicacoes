from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.exceptions import (
    AuthError,
    ConflictError,
    NotFoundError,
    PermissionDeniedError,
    register_exception_handlers,
)


def _client() -> TestClient:
    app = FastAPI()
    register_exception_handlers(app)

    @app.get("/notfound")
    def _nf() -> None:
        raise NotFoundError("medicamento não encontrado")

    @app.get("/forbidden")
    def _fb() -> None:
        raise PermissionDeniedError("sem permissão")

    @app.get("/conflict")
    def _cf() -> None:
        raise ConflictError("email já existe")

    @app.get("/auth")
    def _au() -> None:
        raise AuthError("credenciais inválidas")

    return TestClient(app)


def test_notfound_maps_to_404() -> None:
    response = _client().get("/notfound")

    assert response.status_code == 404
    assert response.json() == {"detail": "medicamento não encontrado"}


def test_permission_maps_to_403() -> None:
    assert _client().get("/forbidden").status_code == 403


def test_conflict_maps_to_409() -> None:
    assert _client().get("/conflict").status_code == 409


def test_auth_maps_to_401() -> None:
    assert _client().get("/auth").status_code == 401
