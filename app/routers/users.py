"""Rotas de gestão de usuários (admin)."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends

from app.core.dependencies import get_user_service, require_admin
from app.domain import User
from app.schemas.user import RoleUpdate, UserOut
from app.services.user_service import UserService

router = APIRouter(prefix="/users", tags=["users"])

ServiceDep = Annotated[UserService, Depends(get_user_service)]


@router.get("", response_model=list[UserOut])
async def list_users(
    service: ServiceDep, _: Annotated[User, Depends(require_admin)]
) -> list[UserOut]:
    users = await service.list_all()
    return [UserOut.model_validate(u) for u in users]


@router.patch("/{user_id}/role", response_model=UserOut)
async def update_role(
    user_id: UUID,
    body: RoleUpdate,
    service: ServiceDep,
    _: Annotated[User, Depends(require_admin)],
) -> UserOut:
    user = await service.set_role(user_id, body.role)
    return UserOut.model_validate(user)
