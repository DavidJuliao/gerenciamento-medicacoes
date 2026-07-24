"""Dispatcher que enfileira tasks Celery (implementa TaskDispatcher).

O enfileiramento é adiado para o evento ``after_commit`` da sessão da
requisição: a mensagem só é publicada no broker depois que a transação foi
efetivamente commitada. Isso evita que o worker consuma a task antes de o
ticket estar persistido (e garante que nenhuma mensagem seja publicada se a
transação sofrer rollback).
"""

from typing import Protocol
from uuid import UUID

from sqlalchemy import event
from sqlalchemy.ext.asyncio import AsyncSession

from app.tasks import ticket_tasks


class _CeleryTask(Protocol):
    def delay(self, arg: str) -> object: ...


class CeleryTaskDispatcher:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    def enqueue_notify_admins(self, ticket_id: UUID) -> None:
        self._publish_after_commit(ticket_tasks.notify_admins_task, ticket_id)

    def enqueue_apply_ticket(self, ticket_id: UUID) -> None:
        self._publish_after_commit(ticket_tasks.apply_ticket_task, ticket_id)

    def _publish_after_commit(self, task: _CeleryTask, ticket_id: UUID) -> None:
        arg = str(ticket_id)

        @event.listens_for(self._session.sync_session, "after_commit", once=True)
        def _publish(_session: object) -> None:
            task.delay(arg)
