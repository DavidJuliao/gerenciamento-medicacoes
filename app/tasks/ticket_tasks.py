"""Tasks Celery de notificação e aplicação de chamados."""

import logging
from typing import Protocol, cast

from elasticsearch import Elasticsearch

from app.core.config import get_settings
from app.domain import TicketAction, TicketStatus
from app.tasks.celery_app import celery_app
from app.tasks.worker_data import (
    SyncTicketStore,
    build_sync_es,
    build_sync_sessionmaker,
)

logger = logging.getLogger(__name__)


class _TicketStore(Protocol):
    def get_ticket(self, ticket_id: str) -> dict[str, object] | None: ...
    def admin_ids(self) -> list[str]: ...
    def add_notification(
        self, recipient_id: str, ticket_id: str, message: str
    ) -> None: ...
    def set_status(self, ticket_id: str, status: str) -> None: ...


class _EsClient(Protocol):
    def index(self, index: str, id: str, document: dict[str, object]) -> None: ...
    def delete(self, index: str, id: str) -> None: ...


def _notify_admins(store: _TicketStore, ticket_id: str) -> None:
    """Cria uma notificação para cada admin sobre um chamado."""
    ticket = store.get_ticket(ticket_id)
    if ticket is None:
        logger.warning("chamado %s não encontrado ao notificar", ticket_id)
        return
    message = f"Novo chamado {ticket['action']} aguardando aprovação"
    for admin_id in store.admin_ids():
        store.add_notification(admin_id, ticket_id, message)


def _apply_ticket(
    store: _TicketStore, es: _EsClient, index: str, ticket_id: str
) -> None:
    """Aplica no Elasticsearch a mudança de um chamado aprovado."""
    ticket = store.get_ticket(ticket_id)
    if ticket is None:
        logger.warning("chamado %s não encontrado ao aplicar", ticket_id)
        return
    try:
        action = TicketAction(str(ticket["action"]))
        if action == TicketAction.DELETE:
            es.delete(index=index, id=str(ticket["medication_id"]))
        else:
            doc_id = str(ticket["medication_id"] or ticket_id)
            payload = cast("dict[str, object]", ticket["payload"])
            es.index(index=index, id=doc_id, document=dict(payload))
        store.set_status(ticket_id, TicketStatus.APPLIED.value)
    except Exception:  # noqa: BLE001 - registra FAILED e relança; não engole o erro
        logger.exception("falha ao aplicar chamado %s", ticket_id)
        store.set_status(ticket_id, TicketStatus.FAILED.value)
        raise


@celery_app.task(name="tickets.notify_admins")  # type: ignore[untyped-decorator]
def notify_admins_task(ticket_id: str) -> None:
    settings = get_settings()
    maker = build_sync_sessionmaker(settings)
    with maker() as session:
        _notify_admins(SyncTicketStore(session), ticket_id)


@celery_app.task(name="tickets.apply_ticket")  # type: ignore[untyped-decorator]
def apply_ticket_task(ticket_id: str) -> None:
    settings = get_settings()
    maker = build_sync_sessionmaker(settings)
    es: Elasticsearch = build_sync_es(settings)
    try:
        with maker() as session:
            # Elasticsearch real (kwargs-only, retorno ObjectApiResponse) atende
            # estruturalmente o _EsClient em runtime; a variância dos stubs
            # oficiais não bate 1:1 com o Protocol enxuto usado nos testes.
            _apply_ticket(
                SyncTicketStore(session),
                es,  # type: ignore[arg-type]
                settings.medications_index,
                ticket_id,
            )
    finally:
        es.close()
