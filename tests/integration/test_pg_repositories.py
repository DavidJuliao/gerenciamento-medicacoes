"""Testes de integração dos repositórios Postgres (requer Postgres real)."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.db.postgres import create_engine, create_sessionmaker
from app.domain import Role, TicketAction, TicketStatus
from app.repositories.notification_repo import PgNotificationRepository
from app.repositories.refresh_token_repo import PgRefreshTokenRepository
from app.repositories.ticket_repo import PgTicketRepository
from app.repositories.user_repo import PgUserRepository


@pytest_asyncio.fixture
async def session() -> AsyncSession:
    engine = create_engine(get_settings())
    maker = create_sessionmaker(engine)
    async with maker() as s:
        yield s
        await s.rollback()
    await engine.dispose()


@pytest.mark.integration
async def test_create_and_get_user_by_email(session: AsyncSession) -> None:
    repo = PgUserRepository(session)

    created = await repo.create("int@b.com", "hash", Role.VIEWER)
    await session.commit()

    fetched = await repo.get_by_email("int@b.com")
    assert fetched is not None
    assert fetched.id == created.id
    assert fetched.role == Role.VIEWER


@pytest.mark.integration
async def test_user_repo_get_by_id_set_role_list_all_and_admin_ids(
    session: AsyncSession,
) -> None:
    repo = PgUserRepository(session)
    email = f"{uuid4()}@b.com"

    created = await repo.create(email, "hash", Role.VIEWER)
    await session.flush()

    fetched = await repo.get_by_id(created.id)
    assert fetched is not None
    assert fetched.email == email

    updated = await repo.set_role(created.id, Role.ADMIN)
    assert updated.role == Role.ADMIN

    admin_ids = await repo.list_admin_ids()
    assert created.id in admin_ids

    all_users = await repo.list_all()
    assert any(u.id == created.id for u in all_users)


@pytest.mark.integration
async def test_user_repo_set_role_missing_raises_keyerror(
    session: AsyncSession,
) -> None:
    repo = PgUserRepository(session)
    with pytest.raises(KeyError):
        await repo.set_role(uuid4(), Role.ADMIN)


@pytest.mark.integration
async def test_refresh_token_repo_create_get_active_and_revoke(
    session: AsyncSession,
) -> None:
    user_repo = PgUserRepository(session)
    token_repo = PgRefreshTokenRepository(session)

    user = await user_repo.create(f"{uuid4()}@b.com", "hash", Role.VIEWER)
    token_hash = uuid4().hex
    expires_at = datetime.now(UTC) + timedelta(days=1)

    await token_repo.create(user.id, token_hash, expires_at)

    active = await token_repo.get_active(token_hash)
    assert active is not None
    assert active.user_id == user.id
    assert active.revoked is False

    await token_repo.revoke(token_hash)

    revoked = await token_repo.get_active(token_hash)
    assert revoked is None


@pytest.mark.integration
async def test_ticket_repo_create_get_list_and_set_status(
    session: AsyncSession,
) -> None:
    user_repo = PgUserRepository(session)
    ticket_repo = PgTicketRepository(session)

    requester = await user_repo.create(f"{uuid4()}@b.com", "hash", Role.EDITOR)
    reviewer = await user_repo.create(f"{uuid4()}@b.com", "hash", Role.ADMIN)

    created = await ticket_repo.create(
        TicketAction.CREATE, None, {"nome": "X"}, requester.id
    )
    assert created.status == TicketStatus.PENDING

    fetched = await ticket_repo.get(created.id)
    assert fetched is not None
    assert fetched.id == created.id

    by_requester = await ticket_repo.list_by_requester(requester.id)
    assert any(t.id == created.id for t in by_requester)

    all_tickets = await ticket_repo.list_all()
    assert any(t.id == created.id for t in all_tickets)

    approved = await ticket_repo.set_status(
        created.id, TicketStatus.APPROVED, reviewed_by=reviewer.id, review_reason="ok"
    )
    assert approved.status == TicketStatus.APPROVED
    assert approved.reviewed_by == reviewer.id
    assert approved.review_reason == "ok"
    assert approved.reviewed_at is not None


@pytest.mark.integration
async def test_ticket_repo_set_status_missing_raises_keyerror(
    session: AsyncSession,
) -> None:
    repo = PgTicketRepository(session)
    with pytest.raises(KeyError):
        await repo.set_status(uuid4(), TicketStatus.APPROVED)


@pytest.mark.integration
async def test_notification_repo_create_list_and_mark_read(
    session: AsyncSession,
) -> None:
    user_repo = PgUserRepository(session)
    ticket_repo = PgTicketRepository(session)
    notification_repo = PgNotificationRepository(session)

    requester = await user_repo.create(f"{uuid4()}@b.com", "hash", Role.VIEWER)
    ticket = await ticket_repo.create(
        TicketAction.CREATE, None, {"nome": "X"}, requester.id
    )

    created = await notification_repo.create(
        requester.id, ticket.id, "Chamado criado"
    )
    assert created.is_read is False

    listed = await notification_repo.list_for_recipient(requester.id)
    assert any(n.id == created.id for n in listed)

    read = await notification_repo.mark_read(created.id)
    assert read.is_read is True


@pytest.mark.integration
async def test_notification_repo_mark_read_missing_raises_keyerror(
    session: AsyncSession,
) -> None:
    repo = PgNotificationRepository(session)
    with pytest.raises(KeyError):
        await repo.mark_read(uuid4())
