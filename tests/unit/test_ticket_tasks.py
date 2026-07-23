# tests/unit/test_ticket_tasks.py
from datetime import UTC, datetime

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


class _FakeMedicationWriter:
    """Espelha o esquema de documento de SyncMedicationRepository."""

    def __init__(self) -> None:
        self.created: list[tuple[str, dict[str, object]]] = []
        self.updated: list[tuple[str, dict[str, object]]] = []
        self.deleted: list[str] = []

    def create(
        self, medication_id: str, payload: dict[str, object]
    ) -> dict[str, object]:
        now = datetime.now(UTC).isoformat()
        document = {**payload, "created_at": now, "updated_at": now}
        self.created.append((medication_id, document))
        return document

    def update(
        self, medication_id: str, payload: dict[str, object]
    ) -> dict[str, object]:
        document = {
            **payload,
            "created_at": "2020-01-01T00:00:00+00:00",
            "updated_at": datetime.now(UTC).isoformat(),
        }
        self.updated.append((medication_id, document))
        return document

    def delete(self, medication_id: str) -> None:
        self.deleted.append(medication_id)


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
    meds = _FakeMedicationWriter()

    _apply_ticket(store, meds, "t1")

    assert len(meds.created) == 1
    assert store.status_updates == ["APPLIED"]


def test_apply_ticket_create_document_includes_timestamps() -> None:
    """Regressão: o documento indexado precisa trazer created_at/updated_at,
    senão EsMedicationRepository._to_domain estoura KeyError na leitura."""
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
    meds = _FakeMedicationWriter()

    _apply_ticket(store, meds, "t1")

    _, document = meds.created[0]
    assert "created_at" in document
    assert "updated_at" in document
    # deve ser um ISO-8601 parseável, igual ao que EsMedicationRepository grava
    datetime.fromisoformat(document["created_at"])
    datetime.fromisoformat(document["updated_at"])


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
    meds = _FakeMedicationWriter()

    _apply_ticket(store, meds, "t1")

    assert meds.deleted == ["med-1"]
    assert store.status_updates == ["APPLIED"]
