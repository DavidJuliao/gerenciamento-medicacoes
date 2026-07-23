from app.cli import bootstrap_admin
from app.domain import Role
from tests.fakes import FakeUserRepository


async def test_bootstrap_creates_admin_once() -> None:
    repo = FakeUserRepository()

    await bootstrap_admin(repo, "admin@b.com", "segredo123")
    await bootstrap_admin(repo, "admin@b.com", "segredo123")

    admins = [u for u in await repo.list_all() if u.role == Role.ADMIN]
    assert len(admins) == 1
    assert admins[0].email == "admin@b.com"
