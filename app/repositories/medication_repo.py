"""Repositório de medicamentos sobre Elasticsearch."""

from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

from elasticsearch import AsyncElasticsearch
from elasticsearch import NotFoundError as EsNotFound

from app.domain import Medication, MedicationData


def _to_domain(doc_id: str, source: dict[str, Any]) -> Medication:
    return Medication(
        id=doc_id,
        nome=source["nome"],
        descricao=source["descricao"],
        laboratorio=source["laboratorio"],
        composicao=source["composicao"],
        created_at=datetime.fromisoformat(source["created_at"]),
        updated_at=datetime.fromisoformat(source["updated_at"]),
    )


class EsMedicationRepository:
    def __init__(self, client: AsyncElasticsearch, index: str) -> None:
        self._client = client
        self._index = index

    async def get(self, medication_id: str) -> Medication | None:
        try:
            resp = await self._client.get(index=self._index, id=medication_id)
        except EsNotFound:
            return None
        return _to_domain(resp["_id"], resp["_source"])

    async def search(
        self, query: str | None, offset: int, limit: int
    ) -> list[Medication]:
        body: dict[str, Any] = (
            {"match": {"nome": query}} if query else {"match_all": {}}
        )
        resp = await self._client.search(
            index=self._index, query=body, from_=offset, size=limit
        )
        return [_to_domain(h["_id"], h["_source"]) for h in resp["hits"]["hits"]]

    async def create(self, data: MedicationData) -> Medication:
        now = datetime.now(UTC)
        med_id = str(uuid4())
        source = {
            "nome": data.nome,
            "descricao": data.descricao,
            "laboratorio": data.laboratorio,
            "composicao": data.composicao,
            "created_at": now.isoformat(),
            "updated_at": now.isoformat(),
        }
        await self._client.index(index=self._index, id=med_id, document=source)
        return _to_domain(med_id, source)

    async def update(self, medication_id: str, data: MedicationData) -> Medication:
        existing = await self.get(medication_id)
        if existing is None:
            raise KeyError(medication_id)
        now = datetime.now(UTC)
        source = {
            "nome": data.nome,
            "descricao": data.descricao,
            "laboratorio": data.laboratorio,
            "composicao": data.composicao,
            "created_at": existing.created_at.isoformat(),
            "updated_at": now.isoformat(),
        }
        await self._client.index(index=self._index, id=medication_id, document=source)
        return _to_domain(medication_id, source)

    async def delete(self, medication_id: str) -> None:
        try:
            await self._client.delete(index=self._index, id=medication_id)
        except EsNotFound:
            return
