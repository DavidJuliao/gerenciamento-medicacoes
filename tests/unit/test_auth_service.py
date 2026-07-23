import pytest

from app.core.config import Settings
from app.core.exceptions import AuthError, ConflictError
from app.core.security import decode_access_token
from app.domain import Role
from app.services.auth_service import AuthService
from tests.fakes import FakeRefreshTokenRepository, FakeUserRepository


@pytest.fixture
def settings() -> Settings:
    return Settings(
        database_url="postgresql+asyncpg://u:p@localhost/db",
        elasticsearch_url="http://localhost:9200",
        redis_url="redis://localhost:6379/0",
        jwt_secret="s" * 32,
        _env_file=None,
    )


@pytest.fixture
def service(settings: Settings) -> AuthService:
    return AuthService(FakeUserRepository(), FakeRefreshTokenRepository(), settings)


async def test_register_creates_viewer(service: AuthService) -> None:
    user = await service.register("a@b.com", "segredo123")

    assert user.role == Role.VIEWER
    assert user.email == "a@b.com"


async def test_register_duplicate_email_raises_conflict(service: AuthService) -> None:
    await service.register("a@b.com", "segredo123")

    with pytest.raises(ConflictError):
        await service.register("a@b.com", "outro12345")


async def test_login_returns_tokens_with_role_claim(
    service: AuthService, settings: Settings
) -> None:
    await service.register("a@b.com", "segredo123")

    pair = await service.login("a@b.com", "segredo123")

    payload = decode_access_token(pair.access_token, settings)
    assert payload.role == "VIEWER"
    assert pair.refresh_token


async def test_login_wrong_password_raises_auth_error(service: AuthService) -> None:
    await service.register("a@b.com", "segredo123")

    with pytest.raises(AuthError):
        await service.login("a@b.com", "errada9999")


async def test_refresh_issues_new_access_token(service: AuthService) -> None:
    await service.register("a@b.com", "segredo123")
    pair = await service.login("a@b.com", "segredo123")

    new_access = await service.refresh(pair.refresh_token)

    assert isinstance(new_access, str) and new_access


async def test_logout_then_refresh_fails(service: AuthService) -> None:
    await service.register("a@b.com", "segredo123")
    pair = await service.login("a@b.com", "segredo123")

    await service.logout(pair.refresh_token)

    with pytest.raises(AuthError):
        await service.refresh(pair.refresh_token)
