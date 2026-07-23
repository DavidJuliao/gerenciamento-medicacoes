"""App factory do FastAPI."""

from fastapi import FastAPI

from app.core.exceptions import register_exception_handlers
from app.routers import auth


def create_app() -> FastAPI:
    """Cria e configura a aplicação FastAPI.

    Nota: os routers de users/medications/tickets/notifications ainda não
    existem (Tasks 18-19) e serão registrados com ``app.include_router(...)``
    quando estiverem prontos. O ``lifespan`` (startup/shutdown) é adicionado
    na Task 20.
    """
    app = FastAPI(title="Gerenciamento de Medicamentos")
    register_exception_handlers(app)
    app.include_router(auth.router)

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    return app
