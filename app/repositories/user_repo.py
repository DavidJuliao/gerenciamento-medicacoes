"""Repositório de usuários sobre Postgres."""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain import Role, User
from app.models.user import UserModel


def _to_domain(row: UserModel) -> User:
    return User(
        id=row.id,
        email=row.email,
        hashed_password=row.hashed_password,
        role=row.role,
        is_active=row.is_active,
        created_at=row.created_at,
    )


class PgUserRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_by_email(self, email: str) -> User | None:
        row = await self._session.scalar(
            select(UserModel).where(UserModel.email == email)
        )
        return _to_domain(row) if row else None

    async def get_by_id(self, user_id: UUID) -> User | None:
        row = await self._session.get(UserModel, user_id)
        return _to_domain(row) if row else None

    async def create(self, email: str, hashed_password: str, role: Role) -> User:
        row = UserModel(email=email, hashed_password=hashed_password, role=role)
        self._session.add(row)
        await self._session.flush()
        return _to_domain(row)

    async def list_all(self) -> list[User]:
        rows = await self._session.scalars(select(UserModel))
        return [_to_domain(r) for r in rows]

    async def set_role(self, user_id: UUID, role: Role) -> User:
        row = await self._session.get(UserModel, user_id)
        if row is None:
            raise KeyError(user_id)
        row.role = role
        await self._session.flush()
        return _to_domain(row)

    async def list_admin_ids(self) -> list[UUID]:
        rows = await self._session.scalars(
            select(UserModel.id).where(UserModel.role == Role.ADMIN)
        )
        return list(rows)
