# tests/unit/test_ticket_tasks.py
from collections.abc import Mapping
from datetime import UTC, datetime

from app.tasks.ticket_tasks import _apply_ticket, _notify_admins


class _FakeSyncTicketStore:
    def __init__(self, ticket: dict[str, object]) -> None:
        self.ticket = ticket
        self.status_updates: list[str] = []
        self.medication_id_writes: list[tuple[str, str]] = []

    def get_ticket(self, ticket_id: str) -> dict[str, object] | None:
        return self.ticket if self.ticket["id"] == ticket_id else None

    def admin_ids(self) -> list[str]:
        return ["admin-1", "admin-2"]

    def add_notification(self, recipient_id: str, ticket_id: str, message: str) -> None:
        self.ticket.setdefault("notifications", []).append(recipient_id)  # type: ignore[attr-defined]

    def set_status(self, ticket_id: str, status: str) -> None:
        self.status_updates.append(status)

    def set_medication_id(self, ticket_id: str, medication_id: str) -> None:
        self.medication_id_writes.append((ticket_id, medication_id))


class _FakeMedicationWriter:
    """Espelha o esquema de documento de SyncMedicationRepository."""

    def __init__(self) -> None:
        self.created: list[tuple[str, dict[str, object]]] = []
        self.updated: list[tuple[str, dict[str, object]]] = []
        self.deleted: list[str] = []

    def create(
        self, medication_id: str, payload: Mapping[str, object]
    ) -> dict[str, object]:
        now = datetime.now(UTC).isoformat()
        document = {**payload, "created_at": now, "updated_at": now}
        self.created.append((medication_id, document))
        return document

    def update(
        self, medication_id: str, payload: Mapping[str, object]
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
    created_at = document["created_at"]
    updated_at = document["updated_at"]
    assert isinstance(created_at, str)
    assert isinstance(updated_at, str)
    # deve ser um ISO-8601 parseável, igual ao que EsMedicationRepository grava
    datetime.fromisoformat(created_at)
    datetime.fromisoformat(updated_at)


def test_apply_ticket_create_writes_back_medication_id() -> None:
    """#2: um CREATE aprovado (medication_id=None) deve gravar o id do
    documento indexado de volta no ticket, para ele ser recuperável."""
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

    indexed_id, _ = meds.created[0]
    assert store.medication_id_writes == [("t1", indexed_id)]


def test_apply_ticket_ignores_ticket_not_approved() -> None:
    """#3: o worker não deve aplicar (nem mudar status) um ticket que não
    esteja APPROVED — ex.: aprovação revertida ou já aplicada."""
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
            "status": "PENDING",
        }
    )
    meds = _FakeMedicationWriter()

    _apply_ticket(store, meds, "t1")

    assert meds.created == []
    assert store.status_updates == []
    assert store.medication_id_writes == []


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
