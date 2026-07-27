"""Testes de integração do repositório de medicamentos (requer Elasticsearch real)."""

import pytest
import pytest_asyncio
from elasticsearch import AsyncElasticsearch

from app.core.config import get_settings
from app.db.elasticsearch import create_es_client, ensure_index
from app.domain import MedicationData
from app.repositories.medication_repo import EsMedicationRepository


@pytest_asyncio.fixture
async def client() -> AsyncElasticsearch:
    es = create_es_client(get_settings())
    await ensure_index(es, "medications_test")
    yield es
    await es.indices.delete(index="medications_test", ignore_unavailable=True)
    await es.close()


@pytest.mark.integration
async def test_create_then_get_medication(client: AsyncElasticsearch) -> None:
    repo = EsMedicationRepository(client, "medications_test")

    created = await repo.create(
        MedicationData("Dipirona", "analgésico", "Lab X", "dipirona sódica")
    )
    await client.indices.refresh(index="medications_test")

    fetched = await repo.get(created.id)
    assert fetched is not None
    assert fetched.nome == "Dipirona"
