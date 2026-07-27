"""Regra de negócio de gestão de usuários."""

from uuid import UUID

from app.core.exceptions import NotFoundError
from app.domain import Role, User
from app.repositories.protocols import UserRepository


class UserService:
    """Service layer for user management."""

    def __init__(self, users: UserRepository) -> None:
        self._users = users

    async def list_all(self) -> list[User]:
        """Lista todos os usuários."""
        return await self._users.list_all()

    async def set_role(self, user_id: UUID, role: Role) -> User:
        """Altera o papel de um usuário.

        Args:
            user_id: The ID of the user to update.
            role: The new role to assign.

        Returns:
            The updated User object.

        Raises:
            NotFoundError: Se o usuário não existir.
        """
        if await self._users.get_by_id(user_id) is None:
            raise NotFoundError("usuário não encontrado")
        return await self._users.set_role(user_id, role)
