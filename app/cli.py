"""Entrypoint de bootstrap (criação do admin inicial)."""

import asyncio

from app.core.config import get_settings
from app.core.security import hash_password
from app.db.postgres import create_engine, create_sessionmaker
from app.domain import Role
from app.repositories.protocols import UserRepository
from app.repositories.user_repo import PgUserRepository


async def bootstrap_admin(users: UserRepository, email: str, password: str) -> None:
    """Cria um admin se ainda não existir (idempotente)."""
    if await users.get_by_email(email) is not None:
        return
    await users.create(email, hash_password(password), Role.ADMIN)


async def _run() -> None:
    settings = get_settings()
    if not settings.bootstrap_admin_email or not settings.bootstrap_admin_password:
        raise SystemExit("Defina BOOTSTRAP_ADMIN_EMAIL e BOOTSTRAP_ADMIN_PASSWORD")
    maker = create_sessionmaker(create_engine(settings))
    async with maker() as session:
        await bootstrap_admin(
            PgUserRepository(session),
            settings.bootstrap_admin_email,
            settings.bootstrap_admin_password,
        )
        await session.commit()


def main() -> None:
    asyncio.run(_run())


if __name__ == "__main__":
    main()
