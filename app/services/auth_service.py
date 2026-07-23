"""Regra de negócio de autenticação: registro, login, refresh e logout."""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from app.core.config import Settings
from app.core.exceptions import AuthError, ConflictError
from app.core.security import (
    create_access_token,
    generate_refresh_token,
    hash_password,
    hash_token,
    verify_password,
)
from app.domain import Role, User
from app.repositories.protocols import RefreshTokenRepository, UserRepository


@dataclass(frozen=True)
class TokenPair:
    access_token: str
    refresh_token: str


class AuthService:
    """Coordena credenciais e emissão/revogação de tokens."""

    def __init__(
        self,
        users: UserRepository,
        refresh_tokens: RefreshTokenRepository,
        settings: Settings,
    ) -> None:
        self._users = users
        self._refresh_tokens = refresh_tokens
        self._settings = settings

    async def register(self, email: str, password: str) -> User:
        """Cria um usuário VIEWER.

        Raises:
            ConflictError: Se o email já estiver cadastrado.
        """
        if await self._users.get_by_email(email) is not None:
            raise ConflictError("email já cadastrado")
        return await self._users.create(email, hash_password(password), Role.VIEWER)

    async def login(self, email: str, password: str) -> TokenPair:
        """Autentica e emite access + refresh token.

        Raises:
            AuthError: Se as credenciais forem inválidas ou o usuário inativo.
        """
        user = await self._users.get_by_email(email)
        if user is None or not verify_password(password, user.hashed_password):
            raise AuthError("credenciais inválidas")
        if not user.is_active:
            raise AuthError("usuário inativo")
        return await self._issue_tokens(user)

    async def refresh(self, raw_refresh_token: str) -> str:
        """Emite novo access token a partir de um refresh válido.

        Raises:
            AuthError: Se o refresh for inválido, expirado, revogado ou órfão.
        """
        record = await self._refresh_tokens.get_active(hash_token(raw_refresh_token))
        if record is None or record.expires_at < datetime.now(UTC):
            raise AuthError("refresh token inválido")
        user = await self._users.get_by_id(record.user_id)
        if user is None or not user.is_active:
            raise AuthError("usuário inválido")
        return create_access_token(str(user.id), user.role.value, self._settings)

    async def logout(self, raw_refresh_token: str) -> None:
        """Revoga o refresh token (idempotente)."""
        await self._refresh_tokens.revoke(hash_token(raw_refresh_token))

    async def _issue_tokens(self, user: User) -> TokenPair:
        access = create_access_token(str(user.id), user.role.value, self._settings)
        raw_refresh = generate_refresh_token()
        expires = datetime.now(UTC) + timedelta(
            days=self._settings.refresh_token_expire_days
        )
        await self._refresh_tokens.create(user.id, hash_token(raw_refresh), expires)
        return TokenPair(access_token=access, refresh_token=raw_refresh)
