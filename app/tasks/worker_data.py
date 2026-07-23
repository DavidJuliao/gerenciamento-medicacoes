"""Acesso síncrono a Postgres/Elasticsearch para o worker Celery."""

from typing import Any

from elasticsearch import Elasticsearch
from sqlalchemy import create_engine, select, update
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings
from app.domain import Role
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
