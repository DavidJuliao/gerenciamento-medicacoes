"""Cliente Elasticsearch e bootstrap do índice de medicamentos."""

from elasticsearch import AsyncElasticsearch

from app.core.config import Settings
from app.domain import MEDICATION_FIELDS

# O mapping mantém a configuração de tipo específica do ES por campo (analisadores,
# subcampo keyword, datas), que não pode ser derivada só dos nomes. A asserção
# abaixo garante que ele não fique dessincronizado da fonte única de campos.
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

assert set(MEDICATION_FIELDS) <= set(_MAPPING["properties"]), (
    "mapping do Elasticsearch dessincronizado de MEDICATION_FIELDS"
)


def create_es_client(settings: Settings) -> AsyncElasticsearch:
    """Cria o cliente async do Elasticsearch."""
    return AsyncElasticsearch(hosts=[settings.elasticsearch_url])


async def ensure_index(client: AsyncElasticsearch, index: str) -> None:
    """Cria o índice com o mapping se ele ainda não existir."""
    if not await client.indices.exists(index=index):
        await client.indices.create(index=index, mappings=_MAPPING)
