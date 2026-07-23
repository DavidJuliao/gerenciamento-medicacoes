"""Dispatcher que enfileira tasks Celery (implementa TaskDispatcher)."""

from uuid import UUID

from app.tasks import ticket_tasks


class CeleryTaskDispatcher:
    def enqueue_notify_admins(self, ticket_id: UUID) -> None:
        ticket_tasks.notify_admins_task.delay(str(ticket_id))

    def enqueue_apply_ticket(self, ticket_id: UUID) -> None:
        ticket_tasks.apply_ticket_task.delay(str(ticket_id))
