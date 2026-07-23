"""App factory do FastAPI."""

from fastapi import FastAPI

from app.core.exceptions import register_exception_handlers
from app.routers import auth, medications, notifications, tickets, users


def create_app() -> FastAPI:
    """Cria e configura a aplicação FastAPI.

    Nota: o ``lifespan`` (startup/shutdown) é adicionado na Task 20.
    """
    app = FastAPI(title="Gerenciamento de Medicamentos")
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
