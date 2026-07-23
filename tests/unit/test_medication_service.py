from datetime import UTC, datetime
from uuid import uuid4

import pytest

from app.core.exceptions import NotFoundError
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
