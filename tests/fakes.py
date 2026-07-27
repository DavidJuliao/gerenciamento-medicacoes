"""Repositórios in-memory que implementam os Protocols, para testes unitários."""

from collections.abc import Mapping
from datetime import UTC, datetime
from uuid import UUID, uuid4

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


def _now() -> datetime:
    return datetime.now(UTC)


class FakeUserRepository:
    def __init__(self) -> None:
        self.users: dict[UUID, User] = {}

    async def get_by_email(self, email: str) -> User | None:
        return next((u for u in self.users.values() if u.email == email), None)

    async def get_by_id(self, user_id: UUID) -> User | None:
        return self.users.get(user_id)

    async def create(self, email: str, hashed_password: str, role: Role) -> User:
        user = User(uuid4(), email, hashed_password, role, True, _now())
        self.users[user.id] = user
        return user

    async def list_all(self) -> list[User]:
        return list(self.users.values())

    async def set_role(self, user_id: UUID, role: Role) -> User:
        current = self.users[user_id]
        updated = User(
            current.id, current.email, current.hashed_password, role,
            current.is_active, current.created_at,
        )
        self.users[user_id] = updated
        return updated

    async def list_admin_ids(self) -> list[UUID]:
        return [u.id for u in self.users.values() if u.role == Role.ADMIN]


class FakeRefreshTokenRepository:
    def __init__(self) -> None:
        self.records: dict[str, RefreshTokenRecord] = {}

    async def create(
        self, user_id: UUID, token_hash: str, expires_at: datetime
    ) -> None:
        self.records[token_hash] = RefreshTokenRecord(
            user_id, token_hash, expires_at, revoked=False
        )

    async def get_active(self, token_hash: str) -> RefreshTokenRecord | None:
        record = self.records.get(token_hash)
        if record is None or record.revoked:
            return None
        return record

    async def revoke(self, token_hash: str) -> None:
        record = self.records.get(token_hash)
        if record is not None:
            self.records[token_hash] = RefreshTokenRecord(
                record.user_id, record.token_hash, record.expires_at, revoked=True
            )


class FakeMedicationRepository:
    def __init__(self) -> None:
        self.docs: dict[str, Medication] = {}

    async def get(self, medication_id: str) -> Medication | None:
        return self.docs.get(medication_id)

    async def search(
        self, query: str | None, offset: int, limit: int
    ) -> list[Medication]:
        items = list(self.docs.values())
        if query:
            items = [m for m in items if query.lower() in m.nome.lower()]
        return items[offset : offset + limit]

    async def create(self, data: MedicationData) -> Medication:
        med_id = str(uuid4())
        med = Medication(
            med_id, data.nome, data.descricao, data.laboratorio, data.composicao,
            _now(), _now(),
        )
        self.docs[med_id] = med
        return med

    async def update(self, medication_id: str, data: MedicationData) -> Medication:
        existing = self.docs[medication_id]
        med = Medication(
            medication_id, data.nome, data.descricao, data.laboratorio,
            data.composicao, existing.created_at, _now(),
        )
        self.docs[medication_id] = med
        return med

    async def delete(self, medication_id: str) -> None:
        self.docs.pop(medication_id, None)


class FakeTicketRepository:
    def __init__(self) -> None:
        self.tickets: dict[UUID, Ticket] = {}

    async def create(
        self,
        action: TicketAction,
        medication_id: str | None,
        payload: Mapping[str, object],
        requested_by: UUID,
    ) -> Ticket:
        ticket = Ticket(
            uuid4(), action, medication_id, dict(payload), TicketStatus.PENDING,
            requested_by, None, None, _now(), None,
        )
        self.tickets[ticket.id] = ticket
        return ticket

    async def get(self, ticket_id: UUID) -> Ticket | None:
        return self.tickets.get(ticket_id)

    async def list_all(self) -> list[Ticket]:
        return list(self.tickets.values())

    async def list_by_requester(self, user_id: UUID) -> list[Ticket]:
        return [t for t in self.tickets.values() if t.requested_by == user_id]

    async def set_status(
        self,
        ticket_id: UUID,
        status: TicketStatus,
        reviewed_by: UUID | None = None,
        review_reason: str | None = None,
    ) -> Ticket:
        t = self.tickets[ticket_id]
        updated = Ticket(
            t.id, t.action, t.medication_id, t.payload, status, t.requested_by,
            reviewed_by, review_reason, t.created_at,
            _now() if reviewed_by else t.reviewed_at,
        )
        self.tickets[ticket_id] = updated
        return updated


class FakeNotificationRepository:
    def __init__(self) -> None:
        self.items: dict[UUID, Notification] = {}

    async def create(
        self, recipient_id: UUID, ticket_id: UUID, message: str
    ) -> Notification:
        note = Notification(uuid4(), recipient_id, ticket_id, message, False, _now())
        self.items[note.id] = note
        return note

    async def list_for_recipient(self, recipient_id: UUID) -> list[Notification]:
        return [n for n in self.items.values() if n.recipient_id == recipient_id]

    async def mark_read(
        self, notification_id: UUID, recipient_id: UUID
    ) -> Notification | None:
        n = self.items.get(notification_id)
        if n is None or n.recipient_id != recipient_id:
            return None
        updated = Notification(
            n.id, n.recipient_id, n.ticket_id, n.message, True, n.created_at
        )
        self.items[notification_id] = updated
        return updated


class FakeDispatcher:
    def __init__(self) -> None:
        self.notified: list[UUID] = []
        self.applied: list[UUID] = []

    def enqueue_notify_admins(self, ticket_id: UUID) -> None:
        self.notified.append(ticket_id)

    def enqueue_apply_ticket(self, ticket_id: UUID) -> None:
        self.applied.append(ticket_id)
