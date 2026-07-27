"""Interfaces (Protocol) dos repositórios de persistência."""

from collections.abc import Mapping
from datetime import datetime
from typing import Protocol
from uuid import UUID

from app.domain import (
    Medication,
    MedicationData,
    Notification,
    RefreshTokenRecord,
    Role,
    Ticket,
    TicketAction,
    TicketStatus,
    User,
)


class UserRepository(Protocol):
    async def get_by_email(self, email: str) -> User | None: ...
    async def get_by_id(self, user_id: UUID) -> User | None: ...
    async def create(self, email: str, hashed_password: str, role: Role) -> User: ...
    async def list_all(self) -> list[User]: ...
    async def set_role(self, user_id: UUID, role: Role) -> User: ...
    async def list_admin_ids(self) -> list[UUID]: ...


class RefreshTokenRepository(Protocol):
    async def create(
        self, user_id: UUID, token_hash: str, expires_at: datetime
    ) -> None: ...
    async def get_active(self, token_hash: str) -> RefreshTokenRecord | None: ...
    async def revoke(self, token_hash: str) -> None: ...


class MedicationRepository(Protocol):
    async def get(self, medication_id: str) -> Medication | None: ...
    async def search(
        self, query: str | None, offset: int, limit: int
    ) -> list[Medication]: ...
    async def create(self, data: MedicationData) -> Medication: ...
    async def update(self, medication_id: str, data: MedicationData) -> Medication: ...
    async def delete(self, medication_id: str) -> None: ...


class TicketRepository(Protocol):
    async def create(
        self,
        action: TicketAction,
        medication_id: str | None,
        payload: Mapping[str, object],
        requested_by: UUID,
    ) -> Ticket: ...
    async def get(self, ticket_id: UUID) -> Ticket | None: ...
    async def list_all(self) -> list[Ticket]: ...
    async def list_by_requester(self, user_id: UUID) -> list[Ticket]: ...
    async def set_status(
        self,
        ticket_id: UUID,
        status: TicketStatus,
        reviewed_by: UUID | None = None,
        review_reason: str | None = None,
    ) -> Ticket: ...


class NotificationRepository(Protocol):
    async def create(
        self, recipient_id: UUID, ticket_id: UUID, message: str
    ) -> Notification: ...
    async def list_for_recipient(self, recipient_id: UUID) -> list[Notification]: ...
    async def mark_read(
        self, notification_id: UUID, recipient_id: UUID
    ) -> Notification | None: ...
