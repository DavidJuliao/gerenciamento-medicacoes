"""App factory do FastAPI."""

from fastapi import FastAPI

from app.core.exceptions import register_exception_handlers


def create_app() -> FastAPI:
    """Cria e configura a aplicação FastAPI.

    Nota: os routers (auth/users/medications/tickets/notifications) ainda não
    existem (Tasks 17-19) e serão registrados com ``app.include_router(...)``
    quando estiverem prontos. O ``lifespan`` (startup/shutdown) é adicionado
    na Task 20.
    """
    app = FastAPI(title="Gerenciamento de Medicamentos")
    register_exception_handlers(app)

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    return app
