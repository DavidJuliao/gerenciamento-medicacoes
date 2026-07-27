"""Testes do CeleryTaskDispatcher: publicação adiada para após o commit."""

from uuid import uuid4

from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from app.tasks import ticket_tasks
from app.tasks.dispatcher import CeleryTaskDispatcher


class _AsyncSessionStub:
    """Imita AsyncSession expondo apenas ``sync_session`` (onde ficam os eventos)."""

    def __init__(self, sync_session: Session) -> None:
        self.sync_session = sync_session


def _dispatcher_with_session() -> tuple[CeleryTaskDispatcher, Session]:
    engine = create_engine("sqlite://")
    sync_session = Session(engine)
    sync_session.execute(text("select 1"))  # garante uma transação ativa
    return CeleryTaskDispatcher(_AsyncSessionStub(sync_session)), sync_session


def test_notify_admins_published_only_after_commit(monkeypatch) -> None:
    published: list[str] = []
    monkeypatch.setattr(
        ticket_tasks.notify_admins_task, "delay", published.append
    )
    dispatcher, session = _dispatcher_with_session()
    ticket_id = uuid4()

    dispatcher.enqueue_notify_admins(ticket_id)
    assert published == []  # nada publicado enquanto a transação está aberta

    session.commit()
    assert published == [str(ticket_id)]  # publicado só depois do commit


def test_apply_ticket_published_only_after_commit(monkeypatch) -> None:
    published: list[str] = []
    monkeypatch.setattr(
        ticket_tasks.apply_ticket_task, "delay", published.append
    )
    dispatcher, session = _dispatcher_with_session()
    ticket_id = uuid4()

    dispatcher.enqueue_apply_ticket(ticket_id)
    assert published == []

    session.commit()
    assert published == [str(ticket_id)]


def test_notify_admins_not_published_on_rollback(monkeypatch) -> None:
    published: list[str] = []
    monkeypatch.setattr(
        ticket_tasks.notify_admins_task, "delay", published.append
    )
    dispatcher, session = _dispatcher_with_session()

    dispatcher.enqueue_notify_admins(uuid4())
    session.rollback()  # transação da requisição falhou: sem commit

    assert published == []
