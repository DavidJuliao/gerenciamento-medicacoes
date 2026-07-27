"""Acesso síncrono a Postgres/Elasticsearch para o worker Celery."""

from collections.abc import Mapping
from datetime import UTC, datetime
from typing import Any

from elasticsearch import Elasticsearch
from elasticsearch import NotFoundError as EsNotFound
from sqlalchemy import create_engine, select, update
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings
from app.domain import MEDICATION_FIELDS, Role
from app.models.notification import NotificationModel
from app.models.ticket import TicketModel
from app.models.user import UserModel


def build_sync_sessionmaker(settings: Settings) -> sessionmaker[Session]:
    """Cria o sessionmaker síncrono (psycopg) para o worker."""
    url = settings.database_url.replace("+asyncpg", "+psycopg")
    return sessionmaker(create_engine(url, future=True))


def build_sync_es(settings: Settings) -> Elasticsearch:
    """Cria o cliente Elasticsearch síncrono para o worker."""
    return Elasticsearch(hosts=[settings.elasticsearch_url])


class SyncMedicationRepository:
    """Acesso síncrono a medicamentos no Elasticsearch, usado pelo worker.

    Espelha o esquema de documento de ``EsMedicationRepository`` (mesmos
    campos e timestamps ISO-8601 em UTC), para que ``_to_domain`` consiga
    ler de volta o que o worker gravou.
    """

    def __init__(self, client: Elasticsearch, index: str) -> None:
        self._client = client
        self._index = index

    def get(self, medication_id: str) -> dict[str, Any] | None:
        try:
            resp = self._client.get(index=self._index, id=medication_id)
        except EsNotFound:
            return None
        return dict(resp["_source"])

    def create(
        self, medication_id: str, payload: Mapping[str, object]
    ) -> dict[str, Any]:
        """Indexa um documento novo com ``created_at``/``updated_at`` = agora."""
        now = datetime.now(UTC).isoformat()
        document: dict[str, Any] = {
            field: payload[field] for field in MEDICATION_FIELDS
        }
        document["created_at"] = now
        document["updated_at"] = now
        self._client.index(index=self._index, id=medication_id, document=document)
        return document

    def update(
        self, medication_id: str, payload: Mapping[str, object]
    ) -> dict[str, Any]:
        """Reindexa preservando ``created_at`` e atualizando ``updated_at``.

        Raises:
            KeyError: Se o documento não existir — mesmo contrato de
                ``EsMedicationRepository.update``, para não recriar (ressuscitar)
                um medicamento removido concorrentemente.
        """
        existing = self.get(medication_id)
        if existing is None:
            raise KeyError(medication_id)
        document: dict[str, Any] = {
            field: payload[field] for field in MEDICATION_FIELDS
        }
        document["created_at"] = existing["created_at"]
        document["updated_at"] = datetime.now(UTC).isoformat()
        self._client.index(index=self._index, id=medication_id, document=document)
        return document

    def delete(self, medication_id: str) -> None:
        try:
            self._client.delete(index=self._index, id=medication_id)
        except EsNotFound:
            return


class SyncTicketStore:
    """Acesso síncrono a chamados/usuários/notificações usado pelas tasks."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def get_ticket(self, ticket_id: str) -> dict[str, Any] | None:
        row = self._session.get(TicketModel, ticket_id)
        if row is None:
            return None
        return {
            "id": str(row.id),
            "action": row.action.value,
            "medication_id": row.medication_id,
            "payload": dict(row.payload),
            "status": row.status.value,
        }

    def admin_ids(self) -> list[str]:
        rows = self._session.scalars(
            select(UserModel.id).where(UserModel.role == Role.ADMIN)
        )
        return [str(r) for r in rows]

    def add_notification(
        self, recipient_id: str, ticket_id: str, message: str
    ) -> None:
        self._session.add(
            NotificationModel(
                recipient_id=recipient_id, ticket_id=ticket_id, message=message
            )
        )
        self._session.commit()

    def set_status(self, ticket_id: str, status: str) -> None:
        self._session.execute(
            update(TicketModel)
            .where(TicketModel.id == ticket_id)
            .values(status=status)
        )
        self._session.commit()

    def set_medication_id(self, ticket_id: str, medication_id: str) -> None:
        self._session.execute(
            update(TicketModel)
            .where(TicketModel.id == ticket_id)
            .values(medication_id=medication_id)
        )
        self._session.commit()
