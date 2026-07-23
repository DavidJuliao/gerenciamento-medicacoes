"""Instância Celery configurada a partir das Settings."""

from celery import Celery  # type: ignore[import-untyped]

from app.core.config import get_settings

_settings = get_settings()
celery_app = Celery(
    "medicacoes",
    broker=_settings.redis_url,
    backend=_settings.redis_url,
)
celery_app.conf.task_default_queue = "default"
