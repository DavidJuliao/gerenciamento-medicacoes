"""Regra de negócio de medicamentos, incluindo a decisão de escrita por papel."""

from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass
from typing import Protocol
from uuid import UUID

from app.core.exceptions import NotFoundError, ValidationError
from app.domain import (
    Medication,
    MedicationData,
    MedicationPayload,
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

# Limite padrão de ``index.max_result_window`` do Elasticsearch. Paginar além
# de ``from + size`` = 10000 faz o ES lançar erro; barramos antes com um 400.
_MAX_RESULT_WINDOW = 10000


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
        """Busca medicamentos com paginação.

        Raises:
            ValidationError: Se ``offset + limit`` ultrapassar o
                ``max_result_window`` do Elasticsearch.
        """
        if offset + limit > _MAX_RESULT_WINDOW:
            raise ValidationError(
                "paginação além do limite: offset + limit não pode exceder "
                f"{_MAX_RESULT_WINDOW}"
            )
        return await self._medications.search(query, offset, limit)

    async def create(self, data: MedicationData, actor: User) -> WriteOutcome:
        """Cria um medicamento diretamente ou abre chamado, conforme o papel."""
        return await self._write(
            actor,
            TicketAction.CREATE,
            None,
            _payload(data),
            lambda: self._medications.create(data),
        )

    async def update(
        self, medication_id: str, data: MedicationData, actor: User
    ) -> WriteOutcome:
        """Edita um medicamento diretamente ou abre chamado, conforme o papel."""
        await self.get(medication_id)  # garante existência (NotFoundError)
        return await self._write(
            actor,
            TicketAction.UPDATE,
            medication_id,
            _payload(data),
            lambda: self._medications.update(medication_id, data),
        )

    async def delete(self, medication_id: str, actor: User) -> WriteOutcome:
        """Remove um medicamento diretamente ou abre chamado, conforme o papel."""
        await self.get(medication_id)
        return await self._write(
            actor,
            TicketAction.DELETE,
            medication_id,
            {},
            lambda: self._delete_returning_none(medication_id),
        )

    async def _delete_returning_none(self, medication_id: str) -> Medication | None:
        await self._medications.delete(medication_id)
        return None

    async def _write(
        self,
        actor: User,
        action: TicketAction,
        medication_id: str | None,
        payload: Mapping[str, object],
        direct: Callable[[], Awaitable[Medication | None]],
    ) -> WriteOutcome:
        """Aplica direto (ADMIN/EDITOR) ou abre chamado (demais papéis).

        Concentra num só lugar a regra de roteamento de escrita antes
        duplicada em create/update/delete.
        """
        if actor.role in _DIRECT_WRITE_ROLES:
            return WriteOutcome(applied=await direct(), ticket_id=None)
        return await self._open_ticket(action, medication_id, payload, actor)

    async def _open_ticket(
        self,
        action: TicketAction,
        medication_id: str | None,
        payload: Mapping[str, object],
        actor: User,
    ) -> WriteOutcome:
        ticket = await self._tickets.create(action, medication_id, payload, actor.id)
        self._dispatcher.enqueue_notify_admins(ticket.id)
        return WriteOutcome(applied=None, ticket_id=ticket.id)


def _payload(data: MedicationData) -> MedicationPayload:
    return {
        "nome": data.nome,
        "descricao": data.descricao,
        "laboratorio": data.laboratorio,
        "composicao": data.composicao,
    }
