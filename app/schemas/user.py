"""Schemas Pydantic para usuários (requests/responses)."""

from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr

from app.domain import Role


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    email: EmailStr
    role: Role
    is_active: bool


class RoleUpdate(BaseModel):
    role: Role
