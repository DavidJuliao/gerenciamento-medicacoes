"""App factory do FastAPI."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.core.config import get_settings
from app.core.dependencies import close_es_client, get_es_client
from app.core.exceptions import register_exception_handlers
from app.db.elasticsearch import ensure_index
from app.routers import auth, medications, notifications, tickets, users


@asynccontextmanager
async def _lifespan(_: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    client = get_es_client()
    await ensure_index(client, settings.medications_index)
    try:
        yield
    finally:
        await close_es_client()


def create_app() -> FastAPI:
    """Cria e configura a aplicação FastAPI.

    O ``lifespan`` garante a existência do índice de medicamentos no
    Elasticsearch antes de a aplicação começar a servir requisições.
    """
    app = FastAPI(title="Gerenciamento de Medicamentos", lifespan=_lifespan)
    register_exception_handlers(app)
    app.include_router(auth.router)
    app.include_router(medications.router)
    app.include_router(users.router)
    app.include_router(tickets.router)
    app.include_router(notifications.router)

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    return app
