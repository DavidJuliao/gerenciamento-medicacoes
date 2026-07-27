"""Configuração da aplicação lida de variáveis de ambiente."""

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Configuração validada a partir do ambiente / arquivo .env."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str
    elasticsearch_url: str
    redis_url: str
    jwt_secret: str = Field(min_length=32)
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 15
    refresh_token_expire_days: int = 7
    medications_index: str = "medications"
    bootstrap_admin_email: str | None = None
    bootstrap_admin_password: str | None = None


def get_settings() -> Settings:
    """Constrói as configurações a partir do ambiente.

    Returns:
        Instância de Settings validada.
    """
    return Settings()
