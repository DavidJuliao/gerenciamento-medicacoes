"""Repositório de notificações sobre Postgres."""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain import Notification
from app.models.notification import NotificationModel


def _to_domain(row: NotificationModel) -> Notification:
    return Notification(
        id=row.id,
        recipient_id=row.recipient_id,
        ticket_id=row.ticket_id,
        message=row.message,
        is_read=row.is_read,
        created_at=row.created_at,
    )


class PgNotificationRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def create(
        self, recipient_id: UUID, ticket_id: UUID, message: str
    ) -> Notification:
        row = NotificationModel(
            recipient_id=recipient_id, ticket_id=ticket_id, message=message
        )
        self._session.add(row)
        await self._session.flush()
        return _to_domain(row)

    async def list_for_recipient(self, recipient_id: UUID) -> list[Notification]:
        rows = await self._session.scalars(
            select(NotificationModel)
            .where(NotificationModel.recipient_id == recipient_id)
            .order_by(NotificationModel.created_at.desc())
        )
        return [_to_domain(r) for r in rows]

    async def mark_read(
        self, notification_id: UUID, recipient_id: UUID
    ) -> Notification | None:
        """Marca como lida verificando a posse numa única busca por id.

        Retorna ``None`` se a notificação não existir ou não pertencer ao
        ``recipient_id``.
        """
        row = await self._session.get(NotificationModel, notification_id)
        if row is None or row.recipient_id != recipient_id:
            return None
        row.is_read = True
        await self._session.flush()
        return _to_domain(row)
