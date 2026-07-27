# Gerenciamento de Medicamentos

API backend para CRUD de medicamentos com autenticação JWT, papéis e fluxo de
aprovação por chamados.

## Requisitos
- Python 3.11+, uv, Docker.

## Setup
```bash
uv pip install -e ".[all]"
cp .env.example .env   # ajuste os valores
docker-compose up -d postgres elasticsearch redis
alembic upgrade head
python -m app.cli      # cria o admin (usa BOOTSTRAP_ADMIN_*)
```

## Executar
```bash
uvicorn app.main:create_app --factory --reload
celery -A app.tasks.celery_app.celery_app worker --loglevel=info
```

## Qualidade
```bash
ruff check . && ruff format --check . && mypy app && pytest
pytest -m "not integration"   # apenas unit/api
```

## Variáveis de ambiente (.env)
- `DATABASE_URL=postgresql+asyncpg://meds:meds@localhost:5432/meds`
- `ELASTICSEARCH_URL=http://localhost:9200`
- `REDIS_URL=redis://localhost:6379/0`
- `JWT_SECRET=` (>=32 chars)
- `BOOTSTRAP_ADMIN_EMAIL=`, `BOOTSTRAP_ADMIN_PASSWORD=`
