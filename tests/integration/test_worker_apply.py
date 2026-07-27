"""Teste de integração: round-trip worker (síncrono) -> Elasticsearch -> API.

Reproduz o caminho real de um chamado CREATE aprovado: `_apply_ticket` (o
código do worker Celery) grava no Elasticsearch via `SyncMedicationRepository`
e, em seguida, `EsMedicationRepository.get` (usado pela API) precisa ler o
documento de volta sem KeyError em `created_at`/`updated_at`.
"""

import pytest
import pytest_asyncio
from elasticsearch import AsyncElasticsearch, Elasticsearch

from app.core.config import get_settings
from app.db.elasticsearch import create_es_client, ensure_index
from app.domain import TicketStatus
from app.repositories.medication_repo import EsMedicationRepository
from app.tasks.ticket_tasks import _apply_ticket
from app.tasks.worker_data import SyncMedicationRepository

_INDEX = "medications_test_worker"


class _FakeTicketStore:
    """Ticket store mínimo, só o suficiente para exercitar `_apply_ticket`."""

    def __init__(self, ticket: dict[str, object]) -> None:
        self.ticket = ticket
        self.status_updates: list[str] = []

    def get_ticket(self, ticket_id: str) -> dict[str, object] | None:
        return self.ticket if self.ticket["id"] == ticket_id else None

    def admin_ids(self) -> list[str]:
        return []

    def add_notification(
        self, recipient_id: str, ticket_id: str, message: str
    ) -> None:
        return None

    def set_status(self, ticket_id: str, status: str) -> None:
        self.status_updates.append(status)

    def set_medication_id(self, ticket_id: str, medication_id: str) -> None:
        return None


@pytest_asyncio.fixture
async def async_client() -> AsyncElasticsearch:
    settings = get_settings()
    client = create_es_client(settings)
    await ensure_index(client, _INDEX)
    yield client
    await client.indices.delete(index=_INDEX, ignore_unavailable=True)
    await client.close()


@pytest.mark.integration
async def test_worker_applies_create_ticket_and_api_reads_it_back(
    async_client: AsyncElasticsearch,
) -> None:
    settings = get_settings()
    sync_es = Elasticsearch(hosts=[settings.elasticsearch_url])
    try:
        meds = SyncMedicationRepository(sync_es, _INDEX)
        store = _FakeTicketStore(
            {
                "id": "ticket-1",
                "action": "CREATE",
                "medication_id": None,
                "payload": {
                    "nome": "Dipirona",
                    "descricao": "analgésico",
                    "laboratorio": "Lab X",
                    "composicao": "dipirona sódica",
                },
                "status": "APPROVED",
            }
        )

        # Mesmo caminho de código que o worker Celery usa em apply_ticket_task.
        _apply_ticket(store, meds, "ticket-1")

        assert store.status_updates == [TicketStatus.APPLIED.value]

        await async_client.indices.refresh(index=_INDEX)

        # Lido pela API (repositório assíncrono usado pelos endpoints REST).
        repo = EsMedicationRepository(async_client, _INDEX)
        fetched = await repo.get("ticket-1")

        assert fetched is not None
        assert fetched.nome == "Dipirona"
        assert fetched.descricao == "analgésico"
        assert fetched.laboratorio == "Lab X"
        assert fetched.composicao == "dipirona sódica"
        assert fetched.created_at is not None
        assert fetched.updated_at is not None

        # A busca (usada por GET /medications) também precisa funcionar.
        results = await repo.search(None, 0, 10)
        assert any(m.id == "ticket-1" for m in results)
    finally:
        sync_es.close()
