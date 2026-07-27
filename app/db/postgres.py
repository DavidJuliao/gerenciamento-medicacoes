"""Configuração do SQLAlchemy async para Postgres."""

from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase

from app.core.config import Settings


class Base(DeclarativeBase):
    """Base declarativa de todos os modelos ORM."""


def create_engine(settings: Settings) -> AsyncEngine:
    """Cria o engine async a partir da configuração."""
    return create_async_engine(settings.database_url, future=True)


def create_sessionmaker(
    engine: AsyncEngine,
) -> async_sessionmaker[AsyncSession]:
    """Cria a fábrica de sessões async."""
    return async_sessionmaker(engine, expire_on_commit=False)
