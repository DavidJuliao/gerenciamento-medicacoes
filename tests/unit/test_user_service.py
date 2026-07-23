"""Tests for UserService."""

from uuid import uuid4

import pytest

from app.core.exceptions import NotFoundError
from app.domain import Role
from app.services.user_service import UserService
from tests.fakes import FakeUserRepository


async def test_set_role_promotes_viewer_to_editor() -> None:
    repo = FakeUserRepository()
    user = await repo.create("a@b.com", "h", Role.VIEWER)
    service = UserService(repo)

    updated = await service.set_role(user.id, Role.EDITOR)

    assert updated.role == Role.EDITOR


async def test_set_role_unknown_user_raises_not_found() -> None:
    service = UserService(FakeUserRepository())

    with pytest.raises(NotFoundError):
        await service.set_role(uuid4(), Role.EDITOR)
