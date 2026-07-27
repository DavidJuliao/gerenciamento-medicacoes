"""Enums e entidades de domínio (imutáveis, sem dependência de infraestrutura)."""

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import TypedDict
from uuid import UUID


class Role(StrEnum):
    ADMIN = "ADMIN"
    EDITOR = "EDITOR"
    VIEWER = "VIEWER"


class TicketAction(StrEnum):
    CREATE = "CREATE"
    UPDATE = "UPDATE"
    DELETE = "DELETE"


class TicketStatus(StrEnum):
    PENDING = "PENDING"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    APPLIED = "APPLIED"
    FAILED = "FAILED"


@dataclass(frozen=True)
class User:
    id: UUID
    email: str
    hashed_password: str
    role: Role
    is_active: bool
    created_at: datetime


@dataclass(frozen=True)
class MedicationData:
    nome: str
    descricao: str
    laboratorio: str
    composicao: str


class MedicationPayload(TypedDict):
    """Forma serializável dos campos de um medicamento.

    Fonte única do conjunto de campos usado no payload de chamados e nos
    documentos do Elasticsearch.
    """

    nome: str
    descricao: str
    laboratorio: str
    composicao: str


# Fonte única dos nomes de campo de um medicamento (derivada do TypedDict).
# Usada para montar documentos/payloads sem reescrever a lista à mão.
MEDICATION_FIELDS: tuple[str, ...] = tuple(MedicationPayload.__annotations__)


@dataclass(frozen=True)
class Medication:
    id: str
    nome: str
    descricao: str
    laboratorio: str
    composicao: str
    created_at: datetime
    updated_at: datetime


@dataclass(frozen=True)
class Ticket:
    id: UUID
    action: TicketAction
    medication_id: str | None
    payload: dict[str, object]
    status: TicketStatus
    requested_by: UUID
    reviewed_by: UUID | None
    review_reason: str | None
    created_at: datetime
    reviewed_at: datetime | None


@dataclass(frozen=True)
class Notification:
    id: UUID
    recipient_id: UUID
    ticket_id: UUID
    message: str
    is_read: bool
    created_at: datetime


@dataclass(frozen=True)
class RefreshTokenRecord:
    user_id: UUID
    token_hash: str
    expires_at: datetime
    revoked: bool
