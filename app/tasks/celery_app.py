"""Instância Celery configurada a partir do ambiente.

Lê o broker/backend diretamente de ``REDIS_URL`` (sem chamar
``get_settings()``) para que importar este módulo — e, por consequência,
qualquer módulo que o importe transitivamente, como ``app.main`` — não exija
validação completa de ``Settings`` (todas as variáveis de ambiente) apenas
para montar a instância Celery.
"""

import os

from celery import Celery  # type: ignore[import-untyped]

_REDIS_URL = os.environ.get("REDIS_URL", "redis://localhost:6379/0")
celery_app = Celery(
    "medicacoes",
    broker=_REDIS_URL,
    backend=_REDIS_URL,
)
celery_app.conf.task_default_queue = "default"
