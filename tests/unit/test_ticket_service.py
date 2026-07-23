from datetime import UTC, datetime
from uuid import uuid4

import pytest

from app.core.exceptions import ConflictError, PermissionDeniedError
from app.domain import Role, TicketAction, TicketStatus, User
from app.services.ticket_service import TicketService
from tests.fakes import FakeDispatcher, FakeTicketRepository


def _user(role: Role) -> User:
    return User(uuid4(), "a@b.com", "h", role, True, datetime.now(UTC))


async def test_list_for_admin_returns_all() -> None:
    tickets = FakeTicketRepository()
    await tickets.create(TicketAction.CREATE, None, {}, uuid4())
    await tickets.create(TicketAction.CREATE, None, {}, uuid4())
    service = TicketService(tickets, FakeDispatcher())

    result = await service.list_for(_user(Role.ADMIN))

    assert len(result) == 2


async def test_list_for_viewer_returns_only_own() -> None:
    tickets = FakeTicketRepository()
    viewer = _user(Role.VIEWER)
    await tickets.create(TicketAction.CREATE, None, {}, viewer.id)
    await tickets.create(TicketAction.CREATE, None, {}, uuid4())
    service = TicketService(tickets, FakeDispatcher())

    result = await service.list_for(viewer)

    assert len(result) == 1
    assert result[0].requested_by == viewer.id


async def test_approve_sets_status_and_enqueues_apply() -> None:
    tickets = FakeTicketRepository()
    dispatcher = FakeDispatcher()
    ticket = await tickets.create(TicketAction.CREATE, None, {}, uuid4())
    service = TicketService(tickets, dispatcher)

    approved = await service.approve(ticket.id, _user(Role.ADMIN))

    assert approved.status == TicketStatus.APPROVED
    assert dispatcher.applied == [ticket.id]


async def test_approve_non_pending_raises_conflict() -> None:
    tickets = FakeTicketRepository()
    ticket = await tickets.create(TicketAction.CREATE, None, {}, uuid4())
    service = TicketService(tickets, FakeDispatcher())
    admin = _user(Role.ADMIN)
    await service.approve(ticket.id, admin)

    with pytest.raises(ConflictError):
        await service.approve(ticket.id, admin)


async def test_reject_records_reason() -> None:
    tickets = FakeTicketRepository()
    ticket = await tickets.create(TicketAction.CREATE, None, {}, uuid4())
    service = TicketService(tickets, FakeDispatcher())

    rejected = await service.reject(ticket.id, _user(Role.ADMIN), "dados incorretos")

    assert rejected.status == TicketStatus.REJECTED
    assert rejected.review_reason == "dados incorretos"


async def test_get_for_other_user_raises_permission() -> None:
    tickets = FakeTicketRepository()
    ticket = await tickets.create(TicketAction.CREATE, None, {}, uuid4())
    service = TicketService(tickets, FakeDispatcher())

    with pytest.raises(PermissionDeniedError):
        await service.get_for(ticket.id, _user(Role.VIEWER))
