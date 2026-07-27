from datetime import UTC, datetime
from uuid import uuid4

import pytest

from app.core.exceptions import NotFoundError, ValidationError
from app.domain import MedicationData, Role, TicketStatus, User
from app.services.medication_service import MedicationService
from tests.fakes import (
    FakeDispatcher,
    FakeMedicationRepository,
    FakeTicketRepository,
)


def _user(role: Role) -> User:
    return User(uuid4(), "a@b.com", "h", role, True, datetime.now(UTC))


def _data() -> MedicationData:
    return MedicationData("Dipirona", "analgésico", "Lab X", "dipirona")


@pytest.fixture
def service() -> MedicationService:
    return MedicationService(
        FakeMedicationRepository(), FakeTicketRepository(), FakeDispatcher()
    )


@pytest.mark.parametrize("role", [Role.ADMIN, Role.EDITOR])
async def test_create_applies_directly_for_writer_roles(
    role: Role, service: MedicationService
) -> None:
    outcome = await service.create(_data(), _user(role))

    assert outcome.ticket_id is None
    assert outcome.applied is not None
    assert outcome.applied.nome == "Dipirona"


async def test_create_by_viewer_opens_ticket_and_notifies() -> None:
    dispatcher = FakeDispatcher()
    service = MedicationService(
        FakeMedicationRepository(), FakeTicketRepository(), dispatcher
    )

    outcome = await service.create(_data(), _user(Role.VIEWER))

    assert outcome.applied is None
    assert outcome.ticket_id is not None
    assert dispatcher.notified == [outcome.ticket_id]


async def test_viewer_ticket_is_pending() -> None:
    tickets = FakeTicketRepository()
    service = MedicationService(FakeMedicationRepository(), tickets, FakeDispatcher())

    outcome = await service.create(_data(), _user(Role.VIEWER))

    ticket = await tickets.get(outcome.ticket_id)  # type: ignore[arg-type]
    assert ticket is not None
    assert ticket.status == TicketStatus.PENDING


async def test_search_beyond_max_window_raises(service: MedicationService) -> None:
    """#5: offset+limit acima de max_result_window deve virar erro de
    validação (400), não um 500 do Elasticsearch."""
    with pytest.raises(ValidationError):
        await service.search(None, 10000, 20)


async def test_search_at_max_window_is_allowed(service: MedicationService) -> None:
    result = await service.search(None, 9980, 20)  # offset+limit == 10000
    assert result == []


async def test_update_missing_medication_raises_not_found(
    service: MedicationService,
) -> None:
    with pytest.raises(NotFoundError):
        await service.update("inexistente", _data(), _user(Role.ADMIN))


async def test_viewer_update_missing_medication_raises_before_ticket() -> None:
    tickets = FakeTicketRepository()
    service = MedicationService(FakeMedicationRepository(), tickets, FakeDispatcher())

    with pytest.raises(NotFoundError):
        await service.update("inexistente", _data(), _user(Role.VIEWER))
    assert await tickets.list_all() == []


@pytest.mark.parametrize("role", [Role.ADMIN, Role.EDITOR])
async def test_update_applies_directly_for_writer_roles(
    role: Role, service: MedicationService
) -> None:
    # Seed a medication first
    seed_outcome = await service.create(_data(), _user(Role.ADMIN))
    med_id = seed_outcome.applied.id  # type: ignore[union-attr]

    # Update as the parametrized role
    updated_data = MedicationData(
        "Paracetamol", "analgésico forte", "Lab Y", "paracetamol"
    )
    outcome = await service.update(med_id, updated_data, _user(role))

    assert outcome.applied is not None
    assert outcome.applied.nome == "Paracetamol"
    assert outcome.ticket_id is None


@pytest.mark.parametrize("role", [Role.ADMIN, Role.EDITOR])
async def test_delete_applies_directly_for_writer_roles(
    role: Role, service: MedicationService
) -> None:
    # Seed a medication first
    seed_outcome = await service.create(_data(), _user(Role.ADMIN))
    med_id = seed_outcome.applied.id  # type: ignore[union-attr]

    # Delete as the parametrized role
    outcome = await service.delete(med_id, _user(role))

    assert outcome.applied is None
    assert outcome.ticket_id is None
    # Verify the medication is gone from the repo
    assert await service._medications.get(med_id) is None


async def test_viewer_delete_opens_ticket() -> None:
    from app.domain import TicketAction

    dispatcher = FakeDispatcher()
    tickets = FakeTicketRepository()
    service = MedicationService(FakeMedicationRepository(), tickets, dispatcher)

    # Seed a medication first
    seed_outcome = await service.create(_data(), _user(Role.ADMIN))
    med_id = seed_outcome.applied.id  # type: ignore[union-attr]

    # Delete as VIEWER
    outcome = await service.delete(med_id, _user(Role.VIEWER))

    assert outcome.ticket_id is not None
    assert outcome.applied is None
    assert outcome.ticket_id in dispatcher.notified
    ticket = await tickets.get(outcome.ticket_id)
    assert ticket is not None
    assert ticket.action == TicketAction.DELETE
    assert ticket.status == TicketStatus.PENDING


async def test_viewer_delete_missing_medication_raises_before_ticket() -> None:
    tickets = FakeTicketRepository()
    service = MedicationService(FakeMedicationRepository(), tickets, FakeDispatcher())

    with pytest.raises(NotFoundError):
        await service.delete("inexistente", _user(Role.VIEWER))
    assert await tickets.list_all() == []
