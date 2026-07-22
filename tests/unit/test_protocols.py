"""Tests for repository protocols."""

from datetime import datetime, timezone
from uuid import UUID, uuid4

from app.domain import Medication, MedicationData, Role, User
from app.repositories.protocols import MedicationRepository, UserRepository


class _FakeUserRepo:
    async def get_by_email(self, email: str) -> User | None:
        return None

    async def get_by_id(self, user_id: UUID) -> User | None:
        return None

    async def create(self, email: str, hashed_password: str, role: Role) -> User:
        return User(uuid4(), email, hashed_password, role, True, datetime.now(timezone.utc))

    async def list_all(self) -> list[User]:
        return []

    async def set_role(self, user_id: UUID, role: Role) -> User:
        raise NotImplementedError

    async def list_admin_ids(self) -> list[UUID]:
        return []


def test_fake_user_repo_is_a_user_repository() -> None:
    repo: UserRepository = _FakeUserRepo()

    assert repo is not None


def test_medication_dataclasses_are_usable() -> None:
    data = MedicationData("Dipirona", "analgésico", "Lab X", "dipirona sódica")

    assert data.nome == "Dipirona"
    _ = MedicationRepository  # referência ao Protocol
