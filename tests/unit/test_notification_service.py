"""Tests for NotificationService."""

from uuid import uuid4

import pytest

from app.core.exceptions import PermissionDeniedError
from app.services.notification_service import NotificationService
from tests.fakes import FakeNotificationRepository


async def test_mark_read_sets_flag() -> None:
    repo = FakeNotificationRepository()
    admin_id = uuid4()
    note = await repo.create(admin_id, uuid4(), "novo chamado")
    service = NotificationService(repo)

    updated = await service.mark_read(note.id, admin_id)

    assert updated.is_read is True


async def test_mark_read_other_recipient_raises_permission() -> None:
    repo = FakeNotificationRepository()
    note = await repo.create(uuid4(), uuid4(), "msg")
    service = NotificationService(repo)

    with pytest.raises(PermissionDeniedError):
        await service.mark_read(note.id, uuid4())
