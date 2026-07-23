"""Cliente Elasticsearch e bootstrap do índice de medicamentos."""

from elasticsearch import AsyncElasticsearch

from app.core.config import Settings

_MAPPING = {
    "properties": {
        "nome": {"type": "text", "fields": {"keyword": {"type": "keyword"}}},
        "descricao": {"type": "text"},
        "laboratorio": {"type": "text", "fields": {"keyword": {"type": "keyword"}}},
        "composicao": {"type": "text"},
        "created_at": {"type": "date"},
        "updated_at": {"type": "date"},
    }
}


def create_es_client(settings: Settings) -> AsyncElasticsearch:
    """Cria o cliente async do Elasticsearch."""
    return AsyncElasticsearch(hosts=[settings.elasticsearch_url])


async def ensure_index(client: AsyncElasticsearch, index: str) -> None:
    """Cria o índice com o mapping se ele ainda não existir."""
    if not await client.indices.exists(index=index):
        await client.indices.create(index=index, mappings=_MAPPING)
