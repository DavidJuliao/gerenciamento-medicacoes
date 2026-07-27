"""Tasks Celery de notificação e aplicação de chamados."""

import logging
from collections.abc import Mapping
from typing import Protocol, cast

from app.core.config import get_settings
from app.domain import TicketAction, TicketStatus
from app.tasks.celery_app import celery_app
from app.tasks.worker_data import (
    SyncMedicationRepository,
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
    def set_medication_id(self, ticket_id: str, medication_id: str) -> None: ...


class _MedicationWriter(Protocol):
    def create(
        self, medication_id: str, payload: Mapping[str, object]
    ) -> dict[str, object]: ...
    def update(
        self, medication_id: str, payload: Mapping[str, object]
    ) -> dict[str, object]: ...
    def delete(self, medication_id: str) -> None: ...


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
    store: _TicketStore, meds: _MedicationWriter, ticket_id: str
) -> None:
    """Aplica no Elasticsearch a mudança de um chamado aprovado.

    Indexa o documento completo (com ``created_at``/``updated_at``), no
    mesmo esquema que ``EsMedicationRepository`` grava, para que a leitura
    via API (``_to_domain``) nunca encontre um documento incompleto.
    """
    ticket = store.get_ticket(ticket_id)
    if ticket is None:
        logger.warning("chamado %s não encontrado ao aplicar", ticket_id)
        return
    if ticket["status"] != TicketStatus.APPROVED.value:
        logger.warning(
            "chamado %s não está APPROVED (status=%s); aplicação ignorada",
            ticket_id,
            ticket["status"],
        )
        return
    try:
        action = TicketAction(str(ticket["action"]))
        if action == TicketAction.DELETE:
            meds.delete(str(ticket["medication_id"]))
        else:
            doc_id = str(ticket["medication_id"] or ticket_id)
            payload = cast("Mapping[str, object]", ticket["payload"])
            if action == TicketAction.CREATE:
                meds.create(doc_id, payload)
                if ticket["medication_id"] is None:
                    # Correlaciona o medicamento criado com o chamado, senão
                    # ele fica inacessível por id (indexado sob o id do ticket).
                    store.set_medication_id(ticket_id, doc_id)
            else:
                meds.update(doc_id, payload)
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
    es = build_sync_es(settings)
    try:
        with maker() as session:
            meds = SyncMedicationRepository(es, settings.medications_index)
            _apply_ticket(SyncTicketStore(session), meds, ticket_id)
    finally:
        es.close()
