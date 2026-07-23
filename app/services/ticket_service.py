"""Regra de negócio dos chamados de aprovação."""

from uuid import UUID

from app.core.exceptions import (
    ConflictError,
    NotFoundError,
    PermissionDeniedError,
)
from app.domain import Role, Ticket, TicketStatus, User
from app.repositories.protocols import TicketRepository
from app.services.medication_service import TaskDispatcher


class TicketService:
    def __init__(self, tickets: TicketRepository, dispatcher: TaskDispatcher) -> None:
        self._tickets = tickets
        self._dispatcher = dispatcher

    async def list_for(self, actor: User) -> list[Ticket]:
        """Lista chamados: todos para admin, apenas os próprios para os demais."""
        if actor.role == Role.ADMIN:
            return await self._tickets.list_all()
        return await self._tickets.list_by_requester(actor.id)

    async def get_for(self, ticket_id: UUID, actor: User) -> Ticket:
        """Retorna um chamado acessível ao ator.

        Raises:
            NotFoundError: Se o chamado não existir.
            PermissionDeniedError: Se não pertencer ao ator e ele não for admin.
        """
        ticket = await self._tickets.get(ticket_id)
        if ticket is None:
            raise NotFoundError("chamado não encontrado")
        if actor.role != Role.ADMIN and ticket.requested_by != actor.id:
            raise PermissionDeniedError("chamado inacessível")
        return ticket

    async def approve(self, ticket_id: UUID, admin: User) -> Ticket:
        """Aprova um chamado pendente e enfileira a aplicação.

        Raises:
            ConflictError: Se o chamado não estiver PENDING.
        """
        ticket = await self._require_pending(ticket_id)
        updated = await self._tickets.set_status(
            ticket.id, TicketStatus.APPROVED, reviewed_by=admin.id
        )
        self._dispatcher.enqueue_apply_ticket(updated.id)
        return updated

    async def reject(self, ticket_id: UUID, admin: User, reason: str) -> Ticket:
        """Rejeita um chamado pendente com um motivo.

        Raises:
            ConflictError: Se o chamado não estiver PENDING.
        """
        ticket = await self._require_pending(ticket_id)
        return await self._tickets.set_status(
            ticket.id, TicketStatus.REJECTED,
            reviewed_by=admin.id, review_reason=reason,
        )

    async def _require_pending(self, ticket_id: UUID) -> Ticket:
        ticket = await self._tickets.get(ticket_id)
        if ticket is None:
            raise NotFoundError("chamado não encontrado")
        if ticket.status != TicketStatus.PENDING:
            raise ConflictError("chamado já foi revisado")
        return ticket
