import jwt
import pytest

from app.core.config import Settings
from app.core.security import (
    create_access_token,
    decode_access_token,
    generate_refresh_token,
    hash_password,
    hash_token,
    verify_password,
)


@pytest.fixture
def settings() -> Settings:
    return Settings(
        database_url="postgresql+asyncpg://u:p@localhost/db",
        elasticsearch_url="http://localhost:9200",
        redis_url="redis://localhost:6379/0",
        jwt_secret="s" * 32,
        _env_file=None,
    )


def test_hash_password_is_not_plaintext_and_verifies() -> None:
    hashed = hash_password("segredo123")

    assert hashed != "segredo123"
    assert verify_password("segredo123", hashed) is True
    assert verify_password("errado", hashed) is False


def test_access_token_roundtrip(settings: Settings) -> None:
    token = create_access_token(subject="user-1", role="ADMIN", settings=settings)

    payload = decode_access_token(token, settings)

    assert payload.sub == "user-1"
    assert payload.role == "ADMIN"


def test_decode_rejects_tampered_token(settings: Settings) -> None:
    token = create_access_token(subject="user-1", role="ADMIN", settings=settings)

    with pytest.raises(jwt.InvalidTokenError):
        decode_access_token(token + "x", settings)


def test_decode_rejects_token_missing_role(settings: Settings) -> None:
    """#4: token validamente assinado mas sem a claim 'role' deve virar
    InvalidTokenError (→ 401), não KeyError (→ 500)."""
    token = jwt.encode(
        {"sub": "user-1"}, settings.jwt_secret, algorithm=settings.jwt_algorithm
    )

    with pytest.raises(jwt.InvalidTokenError):
        decode_access_token(token, settings)


def test_decode_rejects_token_missing_sub(settings: Settings) -> None:
    token = jwt.encode(
        {"role": "ADMIN"}, settings.jwt_secret, algorithm=settings.jwt_algorithm
    )

    with pytest.raises(jwt.InvalidTokenError):
        decode_access_token(token, settings)


def test_refresh_token_is_random_and_hash_is_stable() -> None:
    raw = generate_refresh_token()

    assert len(raw) >= 32
    assert hash_token(raw) == hash_token(raw)
    assert hash_token(raw) != raw
