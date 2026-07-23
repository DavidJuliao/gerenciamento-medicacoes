# tests/unit/test_ticket_tasks.py
from app.tasks.ticket_tasks import _apply_ticket, _notify_admins


class _FakeSyncTicketStore:
    def __init__(self, ticket: dict[str, object]) -> None:
        self.ticket = ticket
        self.status_updates: list[str] = []

    def get_ticket(self, ticket_id: str) -> dict[str, object] | None:
        return self.ticket if self.ticket["id"] == ticket_id else None

    def admin_ids(self) -> list[str]:
        return ["admin-1", "admin-2"]

    def add_notification(self, recipient_id: str, ticket_id: str, message: str) -> None:
        self.ticket.setdefault("notifications", []).append(recipient_id)  # type: ignore[attr-defined]

    def set_status(self, ticket_id: str, status: str) -> None:
        self.status_updates.append(status)


class _FakeEs:
    def __init__(self) -> None:
        self.indexed: list[str] = []
        self.deleted: list[str] = []

    def index(self, index: str, id: str, document: dict[str, object]) -> None:
        self.indexed.append(id)

    def delete(self, index: str, id: str) -> None:
        self.deleted.append(id)


def test_notify_admins_creates_one_notification_per_admin() -> None:
    store = _FakeSyncTicketStore(
        {"id": "t1", "action": "CREATE", "medication_id": None, "payload": {}}
    )

    _notify_admins(store, "t1")

    assert store.ticket["notifications"] == ["admin-1", "admin-2"]


def test_apply_ticket_create_indexes_and_marks_applied() -> None:
    store = _FakeSyncTicketStore(
        {
            "id": "t1",
            "action": "CREATE",
            "medication_id": None,
            "payload": {
                "nome": "Dipirona",
                "descricao": "d",
                "laboratorio": "l",
                "composicao": "c",
            },
            "status": "APPROVED",
        }
    )
    es = _FakeEs()

    _apply_ticket(store, es, "medications", "t1")

    assert len(es.indexed) == 1
    assert store.status_updates == ["APPLIED"]


def test_apply_ticket_delete_removes_and_marks_applied() -> None:
    store = _FakeSyncTicketStore(
        {
            "id": "t1",
            "action": "DELETE",
            "medication_id": "med-1",
            "payload": {},
            "status": "APPROVED",
        }
    )
    es = _FakeEs()

    _apply_ticket(store, es, "medications", "t1")

    assert es.deleted == ["med-1"]
    assert store.status_updates == ["APPLIED"]
