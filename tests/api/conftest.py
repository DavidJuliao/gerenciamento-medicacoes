import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.core.dependencies import (
    get_auth_service,
    get_medication_service,
    get_notification_service,
    get_ticket_service,
    get_user_repo,
    get_user_service,
)
from app.main import create_app
from app.services.auth_service import AuthService
from app.services.medication_service import MedicationService
from app.services.notification_service import NotificationService
from app.services.ticket_service import TicketService
from app.services.user_service import UserService
from tests.fakes import (
    FakeDispatcher,
    FakeMedicationRepository,
    FakeNotificationRepository,
    FakeRefreshTokenRepository,
    FakeTicketRepository,
    FakeUserRepository,
)


@pytest.fixture
def fake_settings() -> Settings:
    return Settings(
        database_url="postgresql+asyncpg://u:p@localhost/db",
        elasticsearch_url="http://localhost:9200",
        redis_url="redis://localhost:6379/0",
        jwt_secret="s" * 32,
        _env_file=None,
    )


@pytest.fixture
def context(fake_settings: Settings):
    users = FakeUserRepository()
    tickets = FakeTicketRepository()
    meds = FakeMedicationRepository()
    notes = FakeNotificationRepository()
    dispatcher = FakeDispatcher()
    refresh = FakeRefreshTokenRepository()
    return {
        "users": users,
        "tickets": tickets,
        "meds": meds,
        "notes": notes,
        "dispatcher": dispatcher,
        "refresh": refresh,
        "settings": fake_settings,
    }


@pytest.fixture
def client(context) -> TestClient:
    app = create_app()
    app.dependency_overrides[get_auth_service] = lambda: AuthService(
        context["users"], context["refresh"], context["settings"]
    )
    app.dependency_overrides[get_user_service] = lambda: UserService(context["users"])
    app.dependency_overrides[get_medication_service] = lambda: MedicationService(
        context["meds"], context["tickets"], context["dispatcher"]
    )
    app.dependency_overrides[get_ticket_service] = lambda: TicketService(
        context["tickets"], context["dispatcher"]
    )
    app.dependency_overrides[get_notification_service] = (
        lambda: NotificationService(context["notes"])
    )
    app.dependency_overrides[get_user_repo] = lambda: context["users"]
    return TestClient(app, raise_server_exceptions=True)
