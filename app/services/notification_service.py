"""Regra de negócio de notificações."""

from uuid import UUID

from app.core.exceptions import PermissionDeniedError
from app.domain import Notification
from app.repositories.protocols import NotificationRepository


class NotificationService:
    """Service layer for notification management."""

    def __init__(self, notifications: NotificationRepository) -> None:
        self._notifications = notifications

    async def list_for(self, recipient_id: UUID) -> list[Notification]:
        """Lista as notificações de um destinatário."""
        return await self._notifications.list_for_recipient(recipient_id)

    async def mark_read(
        self, notification_id: UUID, recipient_id: UUID
    ) -> Notification:
        """Marca uma notificação como lida.

        Args:
            notification_id: The ID of the notification to mark as read.
            recipient_id: The ID of the recipient requesting the action.

        Returns:
            The updated Notification object.

        Raises:
            PermissionDeniedError: Se a notificação não pertencer ao recipient_id.
        """
        owned = await self._notifications.list_for_recipient(recipient_id)
        target = next((n for n in owned if n.id == notification_id), None)
        if target is None:
            raise PermissionDeniedError("notificação inacessível")
        return await self._notifications.mark_read(notification_id)
