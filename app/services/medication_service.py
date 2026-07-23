"""Regra de negócio de medicamentos, incluindo a decisão de escrita por papel."""

from dataclasses import dataclass
from typing import Protocol
from uuid import UUID

from app.core.exceptions import NotFoundError
from app.domain import (
    Medication,
    MedicationData,
    Role,
    TicketAction,
    User,
)
from app.repositories.protocols import MedicationRepository, TicketRepository


class TaskDispatcher(Protocol):
    def enqueue_notify_admins(self, ticket_id: UUID) -> None: ...
    def enqueue_apply_ticket(self, ticket_id: UUID) -> None: ...


@dataclass(frozen=True)
class WriteOutcome:
    applied: Medication | None
    ticket_id: UUID | None


_DIRECT_WRITE_ROLES = {Role.ADMIN, Role.EDITOR}


class MedicationService:
    def __init__(
        self,
        medications: MedicationRepository,
        tickets: TicketRepository,
        dispatcher: TaskDispatcher,
    ) -> None:
        self._medications = medications
        self._tickets = tickets
        self._dispatcher = dispatcher

    async def get(self, medication_id: str) -> Medication:
        """Retorna um medicamento.

        Raises:
            NotFoundError: Se não existir.
        """
        med = await self._medications.get(medication_id)
        if med is None:
            raise NotFoundError("medicamento não encontrado")
        return med

    async def search(
        self, query: str | None, offset: int, limit: int
    ) -> list[Medication]:
        """Busca medicamentos com paginação."""
        return await self._medications.search(query, offset, limit)

    async def create(self, data: MedicationData, actor: User) -> WriteOutcome:
        """Cria um medicamento diretamente ou abre chamado, conforme o papel."""
        if actor.role in _DIRECT_WRITE_ROLES:
            med = await self._medications.create(data)
            return WriteOutcome(applied=med, ticket_id=None)
        return await self._open_ticket(
            TicketAction.CREATE, None, _payload(data), actor
        )

    async def update(
        self, medication_id: str, data: MedicationData, actor: User
    ) -> WriteOutcome:
        """Edita um medicamento diretamente ou abre chamado, conforme o papel."""
        await self.get(medication_id)  # garante existência (NotFoundError)
        if actor.role in _DIRECT_WRITE_ROLES:
            med = await self._medications.update(medication_id, data)
            return WriteOutcome(applied=med, ticket_id=None)
        return await self._open_ticket(
            TicketAction.UPDATE, medication_id, _payload(data), actor
        )

    async def delete(self, medication_id: str, actor: User) -> WriteOutcome:
        """Remove um medicamento diretamente ou abre chamado, conforme o papel."""
        await self.get(medication_id)
        if actor.role in _DIRECT_WRITE_ROLES:
            await self._medications.delete(medication_id)
            return WriteOutcome(applied=None, ticket_id=None)
        return await self._open_ticket(
            TicketAction.DELETE, medication_id, {}, actor
        )

    async def _open_ticket(
        self,
        action: TicketAction,
        medication_id: str | None,
        payload: dict[str, object],
        actor: User,
    ) -> WriteOutcome:
        ticket = await self._tickets.create(action, medication_id, payload, actor.id)
        self._dispatcher.enqueue_notify_admins(ticket.id)
        return WriteOutcome(applied=None, ticket_id=ticket.id)


def _payload(data: MedicationData) -> dict[str, object]:
    return {
        "nome": data.nome,
        "descricao": data.descricao,
        "laboratorio": data.laboratorio,
        "composicao": data.composicao,
    }
