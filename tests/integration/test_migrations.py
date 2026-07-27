import pytest
from sqlalchemy import create_engine, inspect


@pytest.mark.integration
def test_migration_creates_all_tables() -> None:
    # Requer Postgres em localhost:5432 e migração aplicada:
    #   alembic upgrade head
    engine = create_engine("postgresql+psycopg://meds:meds@localhost:5432/meds")
    tables = set(inspect(engine).get_table_names())

    assert {"users", "refresh_tokens", "tickets", "notifications"} <= tables
