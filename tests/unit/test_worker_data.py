"""Testes unitários do SyncMedicationRepository (com stub do cliente ES)."""

from collections.abc import Mapping
from typing import Any

import pytest
from elasticsearch import NotFoundError as EsNotFound

from app.tasks.worker_data import SyncMedicationRepository

_PAYLOAD: Mapping[str, object] = {
    "nome": "Dipirona",
    "descricao": "analgésico",
    "laboratorio": "Lab X",
    "composicao": "dipirona",
}


class _StubEsClient:
    """Cliente ES mínimo: controla se o documento existe e registra o index."""

    def __init__(self, existing: dict[str, Any] | None) -> None:
        self._existing = existing
        self.indexed: list[tuple[str, dict[str, Any]]] = []

    def get(self, index: str, id: str) -> dict[str, Any]:
        if self._existing is None:
            raise EsNotFound(message="not found", meta=None, body=None)  # type: ignore[arg-type]
        return {"_source": self._existing}

    def index(self, index: str, id: str, document: dict[str, Any]) -> None:
        self.indexed.append((id, document))


def test_update_missing_document_raises_keyerror() -> None:
    """#6: update de um documento inexistente deve levantar KeyError (igual ao
    repo async), em vez de recriar silenciosamente o medicamento."""
    repo = SyncMedicationRepository(_StubEsClient(existing=None), "idx")  # type: ignore[arg-type]

    with pytest.raises(KeyError):
        repo.update("med-1", _PAYLOAD)


def test_update_existing_preserves_created_at() -> None:
    existing = {
        "nome": "x",
        "descricao": "x",
        "laboratorio": "x",
        "composicao": "x",
        "created_at": "2020-01-01T00:00:00+00:00",
        "updated_at": "2020-01-01T00:00:00+00:00",
    }
    client = _StubEsClient(existing=existing)
    repo = SyncMedicationRepository(client, "idx")  # type: ignore[arg-type]

    document = repo.update("med-1", _PAYLOAD)

    assert document["created_at"] == "2020-01-01T00:00:00+00:00"
    assert document["updated_at"] != "2020-01-01T00:00:00+00:00"
    assert client.indexed[0][0] == "med-1"
