"""Rotas de notificações (admin)."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends

from app.core.dependencies import get_notification_service, require_admin
from app.domain import User
from app.schemas.notification import NotificationOut
from app.services.notification_service import NotificationService

router = APIRouter(prefix="/notifications", tags=["notifications"])

ServiceDep = Annotated[NotificationService, Depends(get_notification_service)]
AdminUser = Annotated[User, Depends(require_admin)]


@router.get("", response_model=list[NotificationOut])
async def list_notifications(
    service: ServiceDep, admin: AdminUser
) -> list[NotificationOut]:
    notes = await service.list_for(admin.id)
    return [NotificationOut.model_validate(n) for n in notes]


@router.patch("/{notification_id}/read", response_model=NotificationOut)
async def mark_read(
    notification_id: UUID, service: ServiceDep, admin: AdminUser
) -> NotificationOut:
    note = await service.mark_read(notification_id, admin.id)
    return NotificationOut.model_validate(note)
