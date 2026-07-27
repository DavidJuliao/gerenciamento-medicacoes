"""Repositório de chamados sobre Postgres."""

from collections.abc import Mapping
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain import Ticket, TicketAction, TicketStatus
from app.models.ticket import TicketModel


def _to_domain(row: TicketModel) -> Ticket:
    return Ticket(
        id=row.id,
        action=row.action,
        medication_id=row.medication_id,
        payload=dict(row.payload),
        status=row.status,
        requested_by=row.requested_by,
        reviewed_by=row.reviewed_by,
        review_reason=row.review_reason,
        created_at=row.created_at,
        reviewed_at=row.reviewed_at,
    )


class PgTicketRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def create(
        self,
        action: TicketAction,
        medication_id: str | None,
        payload: Mapping[str, object],
        requested_by: UUID,
    ) -> Ticket:
        row = TicketModel(
            action=action,
            medication_id=medication_id,
            payload=dict(payload),
            requested_by=requested_by,
        )
        self._session.add(row)
        await self._session.flush()
        return _to_domain(row)

    async def get(self, ticket_id: UUID) -> Ticket | None:
        row = await self._session.get(TicketModel, ticket_id)
        return _to_domain(row) if row else None

    async def list_all(self) -> list[Ticket]:
        rows = await self._session.scalars(
            select(TicketModel).order_by(TicketModel.created_at.desc())
        )
        return [_to_domain(r) for r in rows]

    async def list_by_requester(self, user_id: UUID) -> list[Ticket]:
        rows = await self._session.scalars(
            select(TicketModel)
            .where(TicketModel.requested_by == user_id)
            .order_by(TicketModel.created_at.desc())
        )
        return [_to_domain(r) for r in rows]

    async def set_status(
        self,
        ticket_id: UUID,
        status: TicketStatus,
        reviewed_by: UUID | None = None,
        review_reason: str | None = None,
    ) -> Ticket:
        row = await self._session.get(TicketModel, ticket_id)
        if row is None:
            raise KeyError(ticket_id)
        row.status = status
        if reviewed_by is not None:
            row.reviewed_by = reviewed_by
            row.reviewed_at = datetime.now(UTC)
        if review_reason is not None:
            row.review_reason = review_reason
        await self._session.flush()
        return _to_domain(row)
