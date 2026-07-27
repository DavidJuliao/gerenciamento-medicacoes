"""Provedores de injeção de dependência do FastAPI."""

from collections.abc import AsyncIterator
from functools import lru_cache
from typing import Annotated
from uuid import UUID

import jwt
from elasticsearch import AsyncElasticsearch
from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings, get_settings
from app.core.exceptions import AuthError, PermissionDeniedError
from app.core.security import decode_access_token
from app.db.elasticsearch import create_es_client
from app.db.postgres import create_engine, create_sessionmaker
from app.domain import Role, User
from app.repositories.medication_repo import EsMedicationRepository
from app.repositories.notification_repo import PgNotificationRepository
from app.repositories.protocols import (
    MedicationRepository,
    NotificationRepository,
    RefreshTokenRepository,
    TicketRepository,
    UserRepository,
)
from app.repositories.refresh_token_repo import PgRefreshTokenRepository
from app.repositories.ticket_repo import PgTicketRepository
from app.repositories.user_repo import PgUserRepository
from app.services.auth_service import AuthService
from app.services.medication_service import MedicationService, TaskDispatcher
from app.services.notification_service import NotificationService
from app.services.ticket_service import TicketService
from app.services.user_service import UserService
from app.tasks.dispatcher import CeleryTaskDispatcher

_bearer = HTTPBearer(auto_error=False)


@lru_cache
def _settings() -> Settings:
    return get_settings()


@lru_cache
def _sessionmaker() -> async_sessionmaker[AsyncSession]:
    return create_sessionmaker(create_engine(_settings()))


@lru_cache
def _es_client() -> AsyncElasticsearch:
    return create_es_client(_settings())


async def close_es_client() -> None:
    """Fecha o cliente ES cacheado (chamar no shutdown da aplicação)."""
    await _es_client().close()
    _es_client.cache_clear()


def get_settings_dep() -> Settings:
    return _settings()


async def get_session() -> AsyncIterator[AsyncSession]:
    async with _sessionmaker()() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise


def get_es_client() -> AsyncElasticsearch:
    """Retorna o cliente ES cacheado (singleton reutilizado entre requisições)."""
    return _es_client()


SessionDep = Annotated[AsyncSession, Depends(get_session)]
EsDep = Annotated[AsyncElasticsearch, Depends(get_es_client)]
SettingsDep = Annotated[Settings, Depends(get_settings_dep)]


def get_user_repo(session: SessionDep) -> UserRepository:
    return PgUserRepository(session)


def get_refresh_repo(session: SessionDep) -> RefreshTokenRepository:
    return PgRefreshTokenRepository(session)


def get_ticket_repo(session: SessionDep) -> TicketRepository:
    return PgTicketRepository(session)


def get_notification_repo(session: SessionDep) -> NotificationRepository:
    return PgNotificationRepository(session)


def get_medication_repo(es: EsDep, settings: SettingsDep) -> MedicationRepository:
    return EsMedicationRepository(es, settings.medications_index)


def get_dispatcher(session: SessionDep) -> TaskDispatcher:
    return CeleryTaskDispatcher(session)


def get_auth_service(
    users: Annotated[UserRepository, Depends(get_user_repo)],
    refresh: Annotated[RefreshTokenRepository, Depends(get_refresh_repo)],
    settings: SettingsDep,
) -> AuthService:
    return AuthService(users, refresh, settings)


def get_user_service(
    users: Annotated[UserRepository, Depends(get_user_repo)],
) -> UserService:
    return UserService(users)


def get_medication_service(
    medications: Annotated[MedicationRepository, Depends(get_medication_repo)],
    tickets: Annotated[TicketRepository, Depends(get_ticket_repo)],
    dispatcher: Annotated[TaskDispatcher, Depends(get_dispatcher)],
) -> MedicationService:
    return MedicationService(medications, tickets, dispatcher)


def get_ticket_service(
    tickets: Annotated[TicketRepository, Depends(get_ticket_repo)],
    dispatcher: Annotated[TaskDispatcher, Depends(get_dispatcher)],
) -> TicketService:
    return TicketService(tickets, dispatcher)


def get_notification_service(
    notifications: Annotated[NotificationRepository, Depends(get_notification_repo)],
) -> NotificationService:
    return NotificationService(notifications)


async def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
    users: Annotated[UserRepository, Depends(get_user_repo)],
    settings: SettingsDep,
) -> User:
    """Resolve o usuário autenticado a partir do Bearer token.

    Raises:
        AuthError: Se o token estiver ausente, for inválido ou o usuário inativo.
    """
    if credentials is None:
        raise AuthError("credenciais ausentes")
    try:
        payload = decode_access_token(credentials.credentials, settings)
    except jwt.InvalidTokenError as exc:
        raise AuthError("token inválido") from exc
    try:
        user_id = UUID(payload.sub)
    except ValueError as exc:
        raise AuthError("token inválido") from exc
    user = await users.get_by_id(user_id)
    if user is None or not user.is_active:
        raise AuthError("usuário inválido")
    return user


def require_admin(
    current: Annotated[User, Depends(get_current_user)],
) -> User:
    """Garante que o usuário atual é admin.

    Raises:
        PermissionDeniedError: Se não for admin.
    """
    if current.role != Role.ADMIN:
        raise PermissionDeniedError("requer papel de administrador")
    return current
