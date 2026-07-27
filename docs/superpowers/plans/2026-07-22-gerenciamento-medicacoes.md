# API de Gerenciamento de Medicamentos — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Construir uma API backend em FastAPI para CRUD de medicamentos com autenticação JWT, autorização por papéis e fluxo de aprovação por chamados processado com Celery.

**Architecture:** Organização por camadas técnicas (`core`, `db`, `models`, `schemas`, `repositories`, `services`, `routers`, `tasks`). Services contêm a regra de negócio e dependem de repositórios definidos como `Protocol` (injetados via dependências do FastAPI), desacoplando a lógica de Postgres (usuários, refresh tokens, chamados, notificações) e Elasticsearch (medicamentos). Tarefas Celery rodam de forma síncrona no worker.

**Tech Stack:** Python 3.11+, FastAPI, Uvicorn, SQLAlchemy 2.0 (async, asyncpg) + Alembic, elasticsearch-py, Celery + Redis, Pydantic v2 + pydantic-settings, PyJWT, passlib/bcrypt, pytest, ruff, mypy, uv.

## Global Constraints

- Python `>=3.11`; `requires-python = ">=3.11"`; `target-version = "py311"`.
- Gerenciar dependências com `uv`; configuração única em `pyproject.toml`.
- `mypy` em modo `strict`; type hints obrigatórios em APIs públicas.
- `ruff` lint com `select = ["E", "F", "W", "I", "UP", "B", "BLE", "SIM", "PTH", "S110", "S112"]` e `line-length = 88`.
- Pydantic valida toda entrada nas fronteiras (HTTP, env); dataclasses para entidades de domínio internas.
- Repositórios são `Protocol`; services recebem dependências por injeção de construtor. Nada de singleton global.
- Nenhuma exceção silenciada (`BLE`/`S110`/`S112` ativos). Exceções de domínio mapeadas por exception handlers.
- Testes em pytest, padrão AAA, um comportamento por teste, mock só nas bordas externas (cliente ES, dispatcher Celery, sessão do worker).
- Docstrings Google em funções/métodos públicos.
- Papéis: `ADMIN`, `EDITOR`, `VIEWER`. Ações de escrita de `VIEWER` geram chamado; `EDITOR`/`ADMIN` escrevem direto.
- Testes que exigem Postgres/Elasticsearch/Redis reais recebem a marca `@pytest.mark.integration` e rodam com `docker-compose up`. Testes unitários não tocam serviços externos.

---

## Estrutura de arquivos (mapa de responsabilidades)

```
app/
  main.py                     # app factory: monta FastAPI, registra routers + handlers
  domain.py                   # enums (Role, TicketAction, TicketStatus) + dataclasses de domínio
  core/
    config.py                 # Settings (pydantic-settings)
    security.py               # hash/verify senha; criar/decodificar JWT; refresh tokens
    exceptions.py             # exceções de domínio + registro de handlers
    dependencies.py           # provedores DI: repos, services, get_current_user, require_role
  db/
    postgres.py               # engine/sessionmaker async + Base declarativa
    elasticsearch.py          # cliente ES async + bootstrap do índice
  models/
    user.py                   # ORM User
    refresh_token.py          # ORM RefreshToken
    ticket.py                 # ORM Ticket
    notification.py           # ORM Notification
  schemas/
    auth.py                   # Register/Login/Token (Pydantic)
    user.py                   # UserOut, RoleUpdate
    medication.py             # MedicationIn, MedicationOut, WriteResponse
    ticket.py                 # TicketOut, RejectIn
    notification.py           # NotificationOut
  repositories/
    protocols.py              # Protocols de todos os repositórios
    user_repo.py              # PgUserRepository
    refresh_token_repo.py     # PgRefreshTokenRepository
    ticket_repo.py            # PgTicketRepository
    notification_repo.py      # PgNotificationRepository
    medication_repo.py        # EsMedicationRepository
  services/
    auth_service.py
    user_service.py
    medication_service.py
    ticket_service.py
    notification_service.py
  tasks/
    celery_app.py             # instância Celery
    dispatcher.py             # CeleryTaskDispatcher (implementa TaskDispatcher)
    worker_data.py            # acesso síncrono a PG/ES para o worker
    ticket_tasks.py           # notify_admins_task, apply_ticket_task
tests/
  conftest.py                 # fixtures compartilhadas (fakes, factories, client)
  unit/                       # services, security, decisão de escrita (sem I/O externo)
  api/                        # TestClient com dependency_overrides
  integration/                # repos reais (marca integration)
alembic/                      # migrações do Postgres
docker-compose.yml
pyproject.toml
```

---

## Task 1: Scaffolding do projeto e tooling

**Files:**
- Create: `pyproject.toml`
- Create: `app/__init__.py`, `app/core/__init__.py`, `app/db/__init__.py`, `app/models/__init__.py`, `app/schemas/__init__.py`, `app/repositories/__init__.py`, `app/services/__init__.py`, `app/routers/__init__.py`, `app/tasks/__init__.py`
- Create: `tests/__init__.py`, `tests/unit/__init__.py`, `tests/api/__init__.py`, `tests/integration/__init__.py`
- Create: `docker-compose.yml`
- Test: `tests/unit/test_smoke.py`

**Interfaces:**
- Consumes: nada.
- Produces: ambiente instalável (`uv pip install -e ".[all]"`), comandos `ruff`/`mypy`/`pytest` funcionais.

- [ ] **Step 1: Escrever o teste smoke**

```python
# tests/unit/test_smoke.py
def test_python_imports_app_package() -> None:
    import app

    assert app is not None
```

- [ ] **Step 2: Criar `pyproject.toml`**

```toml
[project]
name = "gerenciamento-medicacoes"
version = "0.1.0"
description = "API de gerenciamento de medicamentos"
requires-python = ">=3.11"
dependencies = [
    "fastapi>=0.110",
    "uvicorn[standard]>=0.29",
    "pydantic>=2.6",
    "pydantic-settings>=2.2",
    "sqlalchemy>=2.0",
    "asyncpg>=0.29",
    "alembic>=1.13",
    "elasticsearch>=8.13,<9",
    "celery[redis]>=5.3",
    "pyjwt>=2.8",
    "passlib[bcrypt]>=1.7",
]

[project.optional-dependencies]
dev = ["ruff>=0.8", "mypy>=1.13"]
test = [
    "pytest>=8.0",
    "pytest-cov>=4.0",
    "pytest-asyncio>=0.23",
    "pytest-mock>=3.12",
    "httpx>=0.27",
]
all = ["gerenciamento-medicacoes[dev,test]"]

[build-system]
requires = ["hatchling"]
build-backend = "hatchling.build"

[tool.hatch.build.targets.wheel]
packages = ["app"]

[tool.ruff]
target-version = "py311"
line-length = 88

[tool.ruff.lint]
select = ["E", "F", "W", "I", "UP", "B", "BLE", "SIM", "PTH", "S110", "S112"]

[tool.ruff.lint.flake8-bandit]
check-typed-exception = true

[tool.ruff.lint.per-file-ignores]
"tests/**" = ["S101"]

[tool.mypy]
python_version = "3.11"
strict = true
plugins = ["pydantic.mypy"]

[tool.pytest.ini_options]
testpaths = ["tests"]
python_files = ["test_*.py"]
addopts = ["-v", "--tb=short", "--strict-markers", "-ra"]
asyncio_mode = "auto"
markers = [
    "integration: exige Postgres/Elasticsearch/Redis reais (docker-compose up)",
]

[tool.coverage.run]
source = ["app"]
branch = true
omit = ["*/tests/*"]
```

- [ ] **Step 3: Criar os `__init__.py`**

Crie todos os arquivos `__init__.py` listados em **Files** com conteúdo vazio.

- [ ] **Step 4: Criar `docker-compose.yml`**

```yaml
services:
  postgres:
    image: postgres:16
    environment:
      POSTGRES_USER: meds
      POSTGRES_PASSWORD: meds
      POSTGRES_DB: meds
    ports: ["5432:5432"]
  elasticsearch:
    image: docker.elastic.co/elasticsearch/elasticsearch:8.13.4
    environment:
      discovery.type: single-node
      xpack.security.enabled: "false"
      ES_JAVA_OPTS: "-Xms512m -Xmx512m"
    ports: ["9200:9200"]
  redis:
    image: redis:7
    ports: ["6379:6379"]
```

- [ ] **Step 5: Instalar e rodar o teste**

Run: `uv pip install -e ".[all]" && pytest tests/unit/test_smoke.py -v && ruff check . && mypy app`
Expected: teste PASS; `ruff` sem erros; `mypy` sem erros (pacote vazio).

- [ ] **Step 6: Commit**

```bash
git add pyproject.toml app tests docker-compose.yml
git commit -m "chore: scaffolding do projeto, tooling e docker-compose"
```

---

## Task 2: Enums e entidades de domínio

**Files:**
- Create: `app/domain.py`
- Test: `tests/unit/test_domain.py`

**Interfaces:**
- Consumes: nada.
- Produces:
  - `Role(str, Enum)`: `ADMIN`, `EDITOR`, `VIEWER`.
  - `TicketAction(str, Enum)`: `CREATE`, `UPDATE`, `DELETE`.
  - `TicketStatus(str, Enum)`: `PENDING`, `APPROVED`, `REJECTED`, `APPLIED`, `FAILED`.
  - dataclasses: `User(id: UUID, email: str, hashed_password: str, role: Role, is_active: bool, created_at: datetime)`, `Medication(id: str, nome: str, descricao: str, laboratorio: str, composicao: str, created_at: datetime, updated_at: datetime)`, `MedicationData(nome: str, descricao: str, laboratorio: str, composicao: str)`, `Ticket(id: UUID, action: TicketAction, medication_id: str | None, payload: dict[str, object], status: TicketStatus, requested_by: UUID, reviewed_by: UUID | None, review_reason: str | None, created_at: datetime, reviewed_at: datetime | None)`, `Notification(id: UUID, recipient_id: UUID, ticket_id: UUID, message: str, is_read: bool, created_at: datetime)`, `RefreshTokenRecord(user_id: UUID, token_hash: str, expires_at: datetime, revoked: bool)`.

- [ ] **Step 1: Escrever o teste**

```python
# tests/unit/test_domain.py
from app.domain import Role, TicketAction, TicketStatus


def test_role_values() -> None:
    assert Role.ADMIN.value == "ADMIN"
    assert {r.value for r in Role} == {"ADMIN", "EDITOR", "VIEWER"}


def test_ticket_status_has_terminal_states() -> None:
    values = {s.value for s in TicketStatus}
    assert {"PENDING", "APPROVED", "REJECTED", "APPLIED", "FAILED"} == values


def test_ticket_action_values() -> None:
    assert {a.value for a in TicketAction} == {"CREATE", "UPDATE", "DELETE"}
```

- [ ] **Step 2: Rodar o teste (falha)**

Run: `pytest tests/unit/test_domain.py -v`
Expected: FAIL com `ModuleNotFoundError: No module named 'app.domain'`.

- [ ] **Step 3: Implementar `app/domain.py`**

```python
"""Enums e entidades de domínio (imutáveis, sem dependência de infraestrutura)."""

from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from uuid import UUID


class Role(str, Enum):
    ADMIN = "ADMIN"
    EDITOR = "EDITOR"
    VIEWER = "VIEWER"


class TicketAction(str, Enum):
    CREATE = "CREATE"
    UPDATE = "UPDATE"
    DELETE = "DELETE"


class TicketStatus(str, Enum):
    PENDING = "PENDING"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    APPLIED = "APPLIED"
    FAILED = "FAILED"


@dataclass(frozen=True)
class User:
    id: UUID
    email: str
    hashed_password: str
    role: Role
    is_active: bool
    created_at: datetime


@dataclass(frozen=True)
class MedicationData:
    nome: str
    descricao: str
    laboratorio: str
    composicao: str


@dataclass(frozen=True)
class Medication:
    id: str
    nome: str
    descricao: str
    laboratorio: str
    composicao: str
    created_at: datetime
    updated_at: datetime


@dataclass(frozen=True)
class Ticket:
    id: UUID
    action: TicketAction
    medication_id: str | None
    payload: dict[str, object]
    status: TicketStatus
    requested_by: UUID
    reviewed_by: UUID | None
    review_reason: str | None
    created_at: datetime
    reviewed_at: datetime | None


@dataclass(frozen=True)
class Notification:
    id: UUID
    recipient_id: UUID
    ticket_id: UUID
    message: str
    is_read: bool
    created_at: datetime


@dataclass(frozen=True)
class RefreshTokenRecord:
    user_id: UUID
    token_hash: str
    expires_at: datetime
    revoked: bool
```

- [ ] **Step 4: Rodar o teste (passa)**

Run: `pytest tests/unit/test_domain.py -v && mypy app/domain.py`
Expected: PASS; mypy limpo.

- [ ] **Step 5: Commit**

```bash
git add app/domain.py tests/unit/test_domain.py
git commit -m "feat: enums e entidades de domínio"
```

---

## Task 3: Configuração (Settings)

**Files:**
- Create: `app/core/config.py`
- Test: `tests/unit/test_config.py`

**Interfaces:**
- Consumes: nada.
- Produces: `Settings` (pydantic-settings) com campos `database_url: str`, `elasticsearch_url: str`, `redis_url: str`, `jwt_secret: str`, `jwt_algorithm: str = "HS256"`, `access_token_expire_minutes: int = 15`, `refresh_token_expire_days: int = 7`, `medications_index: str = "medications"`, `bootstrap_admin_email: str | None = None`, `bootstrap_admin_password: str | None = None`. Função `get_settings() -> Settings` (lê o ambiente uma vez por chamada; **não** é singleton global — é injetada por DI).

- [ ] **Step 1: Escrever o teste**

```python
# tests/unit/test_config.py
import pytest

from app.core.config import Settings


def test_settings_read_from_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://u:p@localhost/db")
    monkeypatch.setenv("ELASTICSEARCH_URL", "http://localhost:9200")
    monkeypatch.setenv("REDIS_URL", "redis://localhost:6379/0")
    monkeypatch.setenv("JWT_SECRET", "x" * 32)

    settings = Settings()

    assert settings.jwt_algorithm == "HS256"
    assert settings.access_token_expire_minutes == 15
    assert settings.medications_index == "medications"


def test_settings_missing_required_field_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("JWT_SECRET", raising=False)

    with pytest.raises(ValueError):
        Settings(_env_file=None)
```

- [ ] **Step 2: Rodar o teste (falha)**

Run: `pytest tests/unit/test_config.py -v`
Expected: FAIL com `ModuleNotFoundError`.

- [ ] **Step 3: Implementar `app/core/config.py`**

```python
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
```

- [ ] **Step 4: Rodar o teste (passa)**

Run: `pytest tests/unit/test_config.py -v && mypy app/core/config.py`
Expected: PASS; mypy limpo.

- [ ] **Step 5: Commit**

```bash
git add app/core/config.py tests/unit/test_config.py
git commit -m "feat: configuração via pydantic-settings"
```

---

## Task 4: Segurança (hash de senha e JWT)

**Files:**
- Create: `app/core/security.py`
- Test: `tests/unit/test_security.py`

**Interfaces:**
- Consumes: `Settings` (Task 3).
- Produces:
  - `hash_password(password: str) -> str`
  - `verify_password(password: str, hashed: str) -> bool`
  - `create_access_token(subject: str, role: str, settings: Settings) -> str`
  - `decode_access_token(token: str, settings: Settings) -> TokenPayload` (levanta `InvalidTokenError` do PyJWT em token inválido/expirado)
  - `TokenPayload` dataclass: `sub: str`, `role: str`
  - `generate_refresh_token() -> str` (token opaco aleatório)
  - `hash_token(raw: str) -> str` (SHA-256 hex; usado para armazenar o refresh)

- [ ] **Step 1: Escrever os testes**

```python
# tests/unit/test_security.py
import jwt
import pytest

from app.core.config import Settings
from app.core.security import (
    create_access_token,
    decode_access_token,
    generate_refresh_token,
    hash_password,
    hash_token,
    verify_password,
)


@pytest.fixture
def settings() -> Settings:
    return Settings(
        database_url="postgresql+asyncpg://u:p@localhost/db",
        elasticsearch_url="http://localhost:9200",
        redis_url="redis://localhost:6379/0",
        jwt_secret="s" * 32,
        _env_file=None,
    )


def test_hash_password_is_not_plaintext_and_verifies() -> None:
    hashed = hash_password("segredo123")

    assert hashed != "segredo123"
    assert verify_password("segredo123", hashed) is True
    assert verify_password("errado", hashed) is False


def test_access_token_roundtrip(settings: Settings) -> None:
    token = create_access_token(subject="user-1", role="ADMIN", settings=settings)

    payload = decode_access_token(token, settings)

    assert payload.sub == "user-1"
    assert payload.role == "ADMIN"


def test_decode_rejects_tampered_token(settings: Settings) -> None:
    token = create_access_token(subject="user-1", role="ADMIN", settings=settings)

    with pytest.raises(jwt.InvalidTokenError):
        decode_access_token(token + "x", settings)


def test_refresh_token_is_random_and_hash_is_stable() -> None:
    raw = generate_refresh_token()

    assert len(raw) >= 32
    assert hash_token(raw) == hash_token(raw)
    assert hash_token(raw) != raw
```

- [ ] **Step 2: Rodar (falha)**

Run: `pytest tests/unit/test_security.py -v`
Expected: FAIL com `ModuleNotFoundError`.

- [ ] **Step 3: Implementar `app/core/security.py`**

```python
"""Utilidades de segurança: hash de senha e tokens JWT/refresh."""

import hashlib
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

import jwt
from passlib.context import CryptContext

from app.core.config import Settings

_pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


@dataclass(frozen=True)
class TokenPayload:
    sub: str
    role: str


def hash_password(password: str) -> str:
    """Gera o hash bcrypt de uma senha."""
    return _pwd_context.hash(password)


def verify_password(password: str, hashed: str) -> bool:
    """Verifica se a senha corresponde ao hash armazenado."""
    return _pwd_context.verify(password, hashed)


def create_access_token(subject: str, role: str, settings: Settings) -> str:
    """Cria um access token JWT assinado.

    Args:
        subject: Identificador do usuário (claim ``sub``).
        role: Papel do usuário (claim ``role``).
        settings: Configuração com segredo e expiração.

    Returns:
        JWT codificado.
    """
    expire = datetime.now(timezone.utc) + timedelta(
        minutes=settings.access_token_expire_minutes
    )
    payload = {"sub": subject, "role": role, "exp": expire}
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)


def decode_access_token(token: str, settings: Settings) -> TokenPayload:
    """Decodifica e valida um access token.

    Raises:
        jwt.InvalidTokenError: Se o token for inválido ou expirado.
    """
    data = jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_algorithm])
    return TokenPayload(sub=str(data["sub"]), role=str(data["role"]))


def generate_refresh_token() -> str:
    """Gera um refresh token opaco aleatório."""
    return secrets.token_urlsafe(48)


def hash_token(raw: str) -> str:
    """Calcula o hash SHA-256 de um token para armazenamento."""
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()
```

- [ ] **Step 4: Rodar (passa)**

Run: `pytest tests/unit/test_security.py -v && mypy app/core/security.py`
Expected: PASS; mypy limpo.

- [ ] **Step 5: Commit**

```bash
git add app/core/security.py tests/unit/test_security.py
git commit -m "feat: hash de senha e tokens JWT/refresh"
```

---

## Task 5: Exceções de domínio e handlers

**Files:**
- Create: `app/core/exceptions.py`
- Test: `tests/unit/test_exceptions.py`

**Interfaces:**
- Consumes: nada.
- Produces:
  - `DomainError(Exception)` base com atributo `detail: str`.
  - `NotFoundError`, `ConflictError`, `PermissionDeniedError`, `AuthError` (subclasses).
  - `register_exception_handlers(app: FastAPI) -> None` que mapeia cada exceção para JSON `{"detail": ...}` com status: `AuthError`→401, `PermissionDeniedError`→403, `NotFoundError`→404, `ConflictError`→409.

- [ ] **Step 1: Escrever o teste**

```python
# tests/unit/test_exceptions.py
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.exceptions import (
    AuthError,
    ConflictError,
    NotFoundError,
    PermissionDeniedError,
    register_exception_handlers,
)


def _client() -> TestClient:
    app = FastAPI()
    register_exception_handlers(app)

    @app.get("/notfound")
    def _nf() -> None:
        raise NotFoundError("medicamento não encontrado")

    @app.get("/forbidden")
    def _fb() -> None:
        raise PermissionDeniedError("sem permissão")

    @app.get("/conflict")
    def _cf() -> None:
        raise ConflictError("email já existe")

    @app.get("/auth")
    def _au() -> None:
        raise AuthError("credenciais inválidas")

    return TestClient(app)


def test_notfound_maps_to_404() -> None:
    response = _client().get("/notfound")

    assert response.status_code == 404
    assert response.json() == {"detail": "medicamento não encontrado"}


def test_permission_maps_to_403() -> None:
    assert _client().get("/forbidden").status_code == 403


def test_conflict_maps_to_409() -> None:
    assert _client().get("/conflict").status_code == 409


def test_auth_maps_to_401() -> None:
    assert _client().get("/auth").status_code == 401
```

- [ ] **Step 2: Rodar (falha)**

Run: `pytest tests/unit/test_exceptions.py -v`
Expected: FAIL com `ModuleNotFoundError`.

- [ ] **Step 3: Implementar `app/core/exceptions.py`**

```python
"""Exceções de domínio e o mapeamento para respostas HTTP."""

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse


class DomainError(Exception):
    """Erro de domínio com mensagem apresentável ao cliente."""

    status_code: int = 400

    def __init__(self, detail: str) -> None:
        super().__init__(detail)
        self.detail = detail


class AuthError(DomainError):
    status_code = 401


class PermissionDeniedError(DomainError):
    status_code = 403


class NotFoundError(DomainError):
    status_code = 404


class ConflictError(DomainError):
    status_code = 409


def register_exception_handlers(app: FastAPI) -> None:
    """Registra o handler que converte DomainError em JSONResponse."""

    async def _handle(_: Request, exc: DomainError) -> JSONResponse:
        return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail})

    app.add_exception_handler(DomainError, _handle)  # type: ignore[arg-type]
```

- [ ] **Step 4: Rodar (passa)**

Run: `pytest tests/unit/test_exceptions.py -v && mypy app/core/exceptions.py`
Expected: PASS; mypy limpo.

- [ ] **Step 5: Commit**

```bash
git add app/core/exceptions.py tests/unit/test_exceptions.py
git commit -m "feat: exceções de domínio e handlers HTTP"
```

---

## Task 6: Protocols dos repositórios

**Files:**
- Create: `app/repositories/protocols.py`
- Test: `tests/unit/test_protocols.py`

**Interfaces:**
- Consumes: entidades de `app.domain` (Task 2).
- Produces os `Protocol` abaixo (todos com métodos `async`):

```python
class UserRepository(Protocol):
    async def get_by_email(self, email: str) -> User | None: ...
    async def get_by_id(self, user_id: UUID) -> User | None: ...
    async def create(self, email: str, hashed_password: str, role: Role) -> User: ...
    async def list_all(self) -> list[User]: ...
    async def set_role(self, user_id: UUID, role: Role) -> User: ...
    async def list_admin_ids(self) -> list[UUID]: ...

class RefreshTokenRepository(Protocol):
    async def create(self, user_id: UUID, token_hash: str, expires_at: datetime) -> None: ...
    async def get_active(self, token_hash: str) -> RefreshTokenRecord | None: ...
    async def revoke(self, token_hash: str) -> None: ...

class MedicationRepository(Protocol):
    async def get(self, medication_id: str) -> Medication | None: ...
    async def search(self, query: str | None, offset: int, limit: int) -> list[Medication]: ...
    async def create(self, data: MedicationData) -> Medication: ...
    async def update(self, medication_id: str, data: MedicationData) -> Medication: ...
    async def delete(self, medication_id: str) -> None: ...

class TicketRepository(Protocol):
    async def create(self, action: TicketAction, medication_id: str | None,
                     payload: dict[str, object], requested_by: UUID) -> Ticket: ...
    async def get(self, ticket_id: UUID) -> Ticket | None: ...
    async def list_all(self) -> list[Ticket]: ...
    async def list_by_requester(self, user_id: UUID) -> list[Ticket]: ...
    async def set_status(self, ticket_id: UUID, status: TicketStatus,
                         reviewed_by: UUID | None = None,
                         review_reason: str | None = None) -> Ticket: ...

class NotificationRepository(Protocol):
    async def create(self, recipient_id: UUID, ticket_id: UUID, message: str) -> Notification: ...
    async def list_for_recipient(self, recipient_id: UUID) -> list[Notification]: ...
    async def mark_read(self, notification_id: UUID) -> Notification: ...
```

- [ ] **Step 1: Escrever o teste (fakes satisfazem os Protocols)**

```python
# tests/unit/test_protocols.py
from datetime import datetime, timezone
from uuid import UUID, uuid4

from app.domain import Medication, MedicationData, Role, User
from app.repositories.protocols import MedicationRepository, UserRepository


class _FakeUserRepo:
    async def get_by_email(self, email: str) -> User | None:
        return None

    async def get_by_id(self, user_id: UUID) -> User | None:
        return None

    async def create(self, email: str, hashed_password: str, role: Role) -> User:
        return User(uuid4(), email, hashed_password, role, True, datetime.now(timezone.utc))

    async def list_all(self) -> list[User]:
        return []

    async def set_role(self, user_id: UUID, role: Role) -> User:
        raise NotImplementedError

    async def list_admin_ids(self) -> list[UUID]:
        return []


def test_fake_user_repo_is_a_user_repository() -> None:
    repo: UserRepository = _FakeUserRepo()

    assert repo is not None


def test_medication_dataclasses_are_usable() -> None:
    data = MedicationData("Dipirona", "analgésico", "Lab X", "dipirona sódica")

    assert data.nome == "Dipirona"
    _ = MedicationRepository  # referência ao Protocol
```

- [ ] **Step 2: Rodar (falha)**

Run: `pytest tests/unit/test_protocols.py -v`
Expected: FAIL com `ModuleNotFoundError`.

- [ ] **Step 3: Implementar `app/repositories/protocols.py`**

```python
"""Interfaces (Protocol) dos repositórios de persistência."""

from datetime import datetime
from typing import Protocol
from uuid import UUID

from app.domain import (
    Medication,
    MedicationData,
    Notification,
    RefreshTokenRecord,
    Role,
    Ticket,
    TicketAction,
    TicketStatus,
    User,
)


class UserRepository(Protocol):
    async def get_by_email(self, email: str) -> User | None: ...
    async def get_by_id(self, user_id: UUID) -> User | None: ...
    async def create(self, email: str, hashed_password: str, role: Role) -> User: ...
    async def list_all(self) -> list[User]: ...
    async def set_role(self, user_id: UUID, role: Role) -> User: ...
    async def list_admin_ids(self) -> list[UUID]: ...


class RefreshTokenRepository(Protocol):
    async def create(
        self, user_id: UUID, token_hash: str, expires_at: datetime
    ) -> None: ...
    async def get_active(self, token_hash: str) -> RefreshTokenRecord | None: ...
    async def revoke(self, token_hash: str) -> None: ...


class MedicationRepository(Protocol):
    async def get(self, medication_id: str) -> Medication | None: ...
    async def search(
        self, query: str | None, offset: int, limit: int
    ) -> list[Medication]: ...
    async def create(self, data: MedicationData) -> Medication: ...
    async def update(self, medication_id: str, data: MedicationData) -> Medication: ...
    async def delete(self, medication_id: str) -> None: ...


class TicketRepository(Protocol):
    async def create(
        self,
        action: TicketAction,
        medication_id: str | None,
        payload: dict[str, object],
        requested_by: UUID,
    ) -> Ticket: ...
    async def get(self, ticket_id: UUID) -> Ticket | None: ...
    async def list_all(self) -> list[Ticket]: ...
    async def list_by_requester(self, user_id: UUID) -> list[Ticket]: ...
    async def set_status(
        self,
        ticket_id: UUID,
        status: TicketStatus,
        reviewed_by: UUID | None = None,
        review_reason: str | None = None,
    ) -> Ticket: ...


class NotificationRepository(Protocol):
    async def create(
        self, recipient_id: UUID, ticket_id: UUID, message: str
    ) -> Notification: ...
    async def list_for_recipient(self, recipient_id: UUID) -> list[Notification]: ...
    async def mark_read(self, notification_id: UUID) -> Notification: ...
```

- [ ] **Step 4: Rodar (passa)**

Run: `pytest tests/unit/test_protocols.py -v && mypy app`
Expected: PASS; mypy limpo.

- [ ] **Step 5: Commit**

```bash
git add app/repositories/protocols.py tests/unit/test_protocols.py
git commit -m "feat: Protocols dos repositórios"
```

---

## Task 7: Fakes de repositório e schemas Pydantic

**Files:**
- Create: `tests/fakes.py`
- Create: `app/schemas/auth.py`, `app/schemas/user.py`, `app/schemas/medication.py`, `app/schemas/ticket.py`, `app/schemas/notification.py`
- Test: `tests/unit/test_schemas.py`

**Interfaces:**
- Consumes: `app.domain`, `app.repositories.protocols`.
- Produces:
  - Fakes in-memory que implementam cada Protocol: `FakeUserRepository`, `FakeRefreshTokenRepository`, `FakeMedicationRepository`, `FakeTicketRepository`, `FakeNotificationRepository`, e um `FakeDispatcher` (ver Task 12) — usados por testes unitários.
  - Schemas Pydantic:
    - `RegisterRequest(email: EmailStr, password: str [min 8])`, `LoginRequest(email: EmailStr, password: str)`, `TokenResponse(access_token: str, refresh_token: str, token_type="bearer")`, `RefreshRequest(refresh_token: str)`.
    - `UserOut(id, email, role, is_active)` com `model_config = ConfigDict(from_attributes=True)`; `RoleUpdate(role: Role)`.
    - `MedicationIn(nome, descricao, laboratorio, composicao)` (todos `min_length=1`); `MedicationOut(id, nome, descricao, laboratorio, composicao, created_at, updated_at)`; `WriteResponse(status: Literal["applied","pending"], medication: MedicationOut | None, ticket_id: UUID | None)`.
    - `TicketOut(id, action, medication_id, payload, status, requested_by, reviewed_by, review_reason, created_at, reviewed_at)`; `RejectRequest(reason: str [min 1])`.
    - `NotificationOut(id, ticket_id, message, is_read, created_at)`.

- [ ] **Step 1: Escrever o teste dos schemas**

```python
# tests/unit/test_schemas.py
import pytest
from pydantic import ValidationError

from app.schemas.auth import RegisterRequest
from app.schemas.medication import MedicationIn


def test_register_requires_min_password_length() -> None:
    with pytest.raises(ValidationError):
        RegisterRequest(email="a@b.com", password="123")


def test_register_accepts_valid_payload() -> None:
    req = RegisterRequest(email="a@b.com", password="segredo123")

    assert req.email == "a@b.com"


def test_medication_in_rejects_empty_nome() -> None:
    with pytest.raises(ValidationError):
        MedicationIn(nome="", descricao="d", laboratorio="l", composicao="c")
```

- [ ] **Step 2: Rodar (falha)**

Run: `pytest tests/unit/test_schemas.py -v`
Expected: FAIL com `ModuleNotFoundError`.

- [ ] **Step 3: Implementar os schemas**

```python
# app/schemas/auth.py
from pydantic import BaseModel, EmailStr, Field


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class RefreshRequest(BaseModel):
    refresh_token: str


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
```

```python
# app/schemas/user.py
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr

from app.domain import Role


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    email: EmailStr
    role: Role
    is_active: bool


class RoleUpdate(BaseModel):
    role: Role
```

```python
# app/schemas/medication.py
from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class MedicationIn(BaseModel):
    nome: str = Field(min_length=1, max_length=200)
    descricao: str = Field(min_length=1)
    laboratorio: str = Field(min_length=1, max_length=200)
    composicao: str = Field(min_length=1)


class MedicationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    nome: str
    descricao: str
    laboratorio: str
    composicao: str
    created_at: datetime
    updated_at: datetime


class WriteResponse(BaseModel):
    status: Literal["applied", "pending"]
    medication: MedicationOut | None = None
    ticket_id: UUID | None = None
```

```python
# app/schemas/ticket.py
from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.domain import TicketAction, TicketStatus


class TicketOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    action: TicketAction
    medication_id: str | None
    payload: dict[str, object]
    status: TicketStatus
    requested_by: UUID
    reviewed_by: UUID | None
    review_reason: str | None
    created_at: datetime
    reviewed_at: datetime | None


class RejectRequest(BaseModel):
    reason: str = Field(min_length=1)
```

```python
# app/schemas/notification.py
from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class NotificationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    ticket_id: UUID
    message: str
    is_read: bool
    created_at: datetime
```

- [ ] **Step 4: Implementar os fakes**

```python
# tests/fakes.py
"""Repositórios in-memory que implementam os Protocols, para testes unitários."""

from datetime import datetime, timezone
from uuid import UUID, uuid4

from app.domain import (
    Medication,
    MedicationData,
    Notification,
    RefreshTokenRecord,
    Role,
    Ticket,
    TicketAction,
    TicketStatus,
    User,
)


def _now() -> datetime:
    return datetime.now(timezone.utc)


class FakeUserRepository:
    def __init__(self) -> None:
        self.users: dict[UUID, User] = {}

    async def get_by_email(self, email: str) -> User | None:
        return next((u for u in self.users.values() if u.email == email), None)

    async def get_by_id(self, user_id: UUID) -> User | None:
        return self.users.get(user_id)

    async def create(self, email: str, hashed_password: str, role: Role) -> User:
        user = User(uuid4(), email, hashed_password, role, True, _now())
        self.users[user.id] = user
        return user

    async def list_all(self) -> list[User]:
        return list(self.users.values())

    async def set_role(self, user_id: UUID, role: Role) -> User:
        current = self.users[user_id]
        updated = User(
            current.id, current.email, current.hashed_password, role,
            current.is_active, current.created_at,
        )
        self.users[user_id] = updated
        return updated

    async def list_admin_ids(self) -> list[UUID]:
        return [u.id for u in self.users.values() if u.role == Role.ADMIN]


class FakeRefreshTokenRepository:
    def __init__(self) -> None:
        self.records: dict[str, RefreshTokenRecord] = {}

    async def create(
        self, user_id: UUID, token_hash: str, expires_at: datetime
    ) -> None:
        self.records[token_hash] = RefreshTokenRecord(
            user_id, token_hash, expires_at, revoked=False
        )

    async def get_active(self, token_hash: str) -> RefreshTokenRecord | None:
        record = self.records.get(token_hash)
        if record is None or record.revoked:
            return None
        return record

    async def revoke(self, token_hash: str) -> None:
        record = self.records.get(token_hash)
        if record is not None:
            self.records[token_hash] = RefreshTokenRecord(
                record.user_id, record.token_hash, record.expires_at, revoked=True
            )


class FakeMedicationRepository:
    def __init__(self) -> None:
        self.docs: dict[str, Medication] = {}

    async def get(self, medication_id: str) -> Medication | None:
        return self.docs.get(medication_id)

    async def search(
        self, query: str | None, offset: int, limit: int
    ) -> list[Medication]:
        items = list(self.docs.values())
        if query:
            items = [m for m in items if query.lower() in m.nome.lower()]
        return items[offset : offset + limit]

    async def create(self, data: MedicationData) -> Medication:
        med_id = str(uuid4())
        med = Medication(
            med_id, data.nome, data.descricao, data.laboratorio, data.composicao,
            _now(), _now(),
        )
        self.docs[med_id] = med
        return med

    async def update(self, medication_id: str, data: MedicationData) -> Medication:
        existing = self.docs[medication_id]
        med = Medication(
            medication_id, data.nome, data.descricao, data.laboratorio,
            data.composicao, existing.created_at, _now(),
        )
        self.docs[medication_id] = med
        return med

    async def delete(self, medication_id: str) -> None:
        self.docs.pop(medication_id, None)


class FakeTicketRepository:
    def __init__(self) -> None:
        self.tickets: dict[UUID, Ticket] = {}

    async def create(
        self,
        action: TicketAction,
        medication_id: str | None,
        payload: dict[str, object],
        requested_by: UUID,
    ) -> Ticket:
        ticket = Ticket(
            uuid4(), action, medication_id, payload, TicketStatus.PENDING,
            requested_by, None, None, _now(), None,
        )
        self.tickets[ticket.id] = ticket
        return ticket

    async def get(self, ticket_id: UUID) -> Ticket | None:
        return self.tickets.get(ticket_id)

    async def list_all(self) -> list[Ticket]:
        return list(self.tickets.values())

    async def list_by_requester(self, user_id: UUID) -> list[Ticket]:
        return [t for t in self.tickets.values() if t.requested_by == user_id]

    async def set_status(
        self,
        ticket_id: UUID,
        status: TicketStatus,
        reviewed_by: UUID | None = None,
        review_reason: str | None = None,
    ) -> Ticket:
        t = self.tickets[ticket_id]
        updated = Ticket(
            t.id, t.action, t.medication_id, t.payload, status, t.requested_by,
            reviewed_by, review_reason, t.created_at,
            _now() if reviewed_by else t.reviewed_at,
        )
        self.tickets[ticket_id] = updated
        return updated


class FakeNotificationRepository:
    def __init__(self) -> None:
        self.items: dict[UUID, Notification] = {}

    async def create(
        self, recipient_id: UUID, ticket_id: UUID, message: str
    ) -> Notification:
        note = Notification(uuid4(), recipient_id, ticket_id, message, False, _now())
        self.items[note.id] = note
        return note

    async def list_for_recipient(self, recipient_id: UUID) -> list[Notification]:
        return [n for n in self.items.values() if n.recipient_id == recipient_id]

    async def mark_read(self, notification_id: UUID) -> Notification:
        n = self.items[notification_id]
        updated = Notification(
            n.id, n.recipient_id, n.ticket_id, n.message, True, n.created_at
        )
        self.items[notification_id] = updated
        return updated


class FakeDispatcher:
    def __init__(self) -> None:
        self.notified: list[UUID] = []
        self.applied: list[UUID] = []

    def enqueue_notify_admins(self, ticket_id: UUID) -> None:
        self.notified.append(ticket_id)

    def enqueue_apply_ticket(self, ticket_id: UUID) -> None:
        self.applied.append(ticket_id)
```

- [ ] **Step 5: Rodar (passa)**

Run: `pytest tests/unit/test_schemas.py -v && mypy app tests/fakes.py`
Expected: PASS; mypy limpo.

- [ ] **Step 6: Commit**

```bash
git add app/schemas tests/fakes.py tests/unit/test_schemas.py
git commit -m "feat: schemas Pydantic e fakes de repositório"
```

---

## Task 8: AuthService

**Files:**
- Create: `app/services/auth_service.py`
- Test: `tests/unit/test_auth_service.py`

**Interfaces:**
- Consumes: `UserRepository`, `RefreshTokenRepository` (Task 6), `Settings` (Task 3), funções de `security` (Task 4), exceções (Task 5).
- Produces:
  - `TokenPair` dataclass: `access_token: str`, `refresh_token: str`.
  - `class AuthService`:
    - `__init__(self, users: UserRepository, refresh_tokens: RefreshTokenRepository, settings: Settings)`
    - `async def register(self, email: str, password: str) -> User` — cria `VIEWER`; `ConflictError` se email existe.
    - `async def login(self, email: str, password: str) -> TokenPair` — `AuthError` se credenciais inválidas ou usuário inativo.
    - `async def refresh(self, raw_refresh_token: str) -> str` — retorna novo access token; `AuthError` se refresh inválido/expirado/revogado.
    - `async def logout(self, raw_refresh_token: str) -> None` — revoga o refresh (idempotente).

- [ ] **Step 1: Escrever os testes**

```python
# tests/unit/test_auth_service.py
import pytest

from app.core.config import Settings
from app.core.exceptions import AuthError, ConflictError
from app.core.security import decode_access_token
from app.domain import Role
from app.services.auth_service import AuthService
from tests.fakes import FakeRefreshTokenRepository, FakeUserRepository


@pytest.fixture
def settings() -> Settings:
    return Settings(
        database_url="postgresql+asyncpg://u:p@localhost/db",
        elasticsearch_url="http://localhost:9200",
        redis_url="redis://localhost:6379/0",
        jwt_secret="s" * 32,
        _env_file=None,
    )


@pytest.fixture
def service(settings: Settings) -> AuthService:
    return AuthService(FakeUserRepository(), FakeRefreshTokenRepository(), settings)


async def test_register_creates_viewer(service: AuthService) -> None:
    user = await service.register("a@b.com", "segredo123")

    assert user.role == Role.VIEWER
    assert user.email == "a@b.com"


async def test_register_duplicate_email_raises_conflict(service: AuthService) -> None:
    await service.register("a@b.com", "segredo123")

    with pytest.raises(ConflictError):
        await service.register("a@b.com", "outro12345")


async def test_login_returns_tokens_with_role_claim(
    service: AuthService, settings: Settings
) -> None:
    await service.register("a@b.com", "segredo123")

    pair = await service.login("a@b.com", "segredo123")

    payload = decode_access_token(pair.access_token, settings)
    assert payload.role == "VIEWER"
    assert pair.refresh_token


async def test_login_wrong_password_raises_auth_error(service: AuthService) -> None:
    await service.register("a@b.com", "segredo123")

    with pytest.raises(AuthError):
        await service.login("a@b.com", "errada9999")


async def test_refresh_issues_new_access_token(service: AuthService) -> None:
    await service.register("a@b.com", "segredo123")
    pair = await service.login("a@b.com", "segredo123")

    new_access = await service.refresh(pair.refresh_token)

    assert isinstance(new_access, str) and new_access


async def test_logout_then_refresh_fails(service: AuthService) -> None:
    await service.register("a@b.com", "segredo123")
    pair = await service.login("a@b.com", "segredo123")

    await service.logout(pair.refresh_token)

    with pytest.raises(AuthError):
        await service.refresh(pair.refresh_token)
```

- [ ] **Step 2: Rodar (falha)**

Run: `pytest tests/unit/test_auth_service.py -v`
Expected: FAIL com `ModuleNotFoundError`.

- [ ] **Step 3: Implementar `app/services/auth_service.py`**

```python
"""Regra de negócio de autenticação: registro, login, refresh e logout."""

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from app.core.config import Settings
from app.core.exceptions import AuthError, ConflictError
from app.core.security import (
    create_access_token,
    generate_refresh_token,
    hash_password,
    hash_token,
    verify_password,
)
from app.domain import Role, User
from app.repositories.protocols import RefreshTokenRepository, UserRepository


@dataclass(frozen=True)
class TokenPair:
    access_token: str
    refresh_token: str


class AuthService:
    """Coordena credenciais e emissão/revogação de tokens."""

    def __init__(
        self,
        users: UserRepository,
        refresh_tokens: RefreshTokenRepository,
        settings: Settings,
    ) -> None:
        self._users = users
        self._refresh_tokens = refresh_tokens
        self._settings = settings

    async def register(self, email: str, password: str) -> User:
        """Cria um usuário VIEWER.

        Raises:
            ConflictError: Se o email já estiver cadastrado.
        """
        if await self._users.get_by_email(email) is not None:
            raise ConflictError("email já cadastrado")
        return await self._users.create(email, hash_password(password), Role.VIEWER)

    async def login(self, email: str, password: str) -> TokenPair:
        """Autentica e emite access + refresh token.

        Raises:
            AuthError: Se as credenciais forem inválidas ou o usuário inativo.
        """
        user = await self._users.get_by_email(email)
        if user is None or not verify_password(password, user.hashed_password):
            raise AuthError("credenciais inválidas")
        if not user.is_active:
            raise AuthError("usuário inativo")
        return await self._issue_tokens(user)

    async def refresh(self, raw_refresh_token: str) -> str:
        """Emite novo access token a partir de um refresh válido.

        Raises:
            AuthError: Se o refresh for inválido, expirado, revogado ou órfão.
        """
        record = await self._refresh_tokens.get_active(hash_token(raw_refresh_token))
        if record is None or record.expires_at < datetime.now(timezone.utc):
            raise AuthError("refresh token inválido")
        user = await self._users.get_by_id(record.user_id)
        if user is None or not user.is_active:
            raise AuthError("usuário inválido")
        return create_access_token(str(user.id), user.role.value, self._settings)

    async def logout(self, raw_refresh_token: str) -> None:
        """Revoga o refresh token (idempotente)."""
        await self._refresh_tokens.revoke(hash_token(raw_refresh_token))

    async def _issue_tokens(self, user: User) -> TokenPair:
        access = create_access_token(str(user.id), user.role.value, self._settings)
        raw_refresh = generate_refresh_token()
        expires = datetime.now(timezone.utc) + timedelta(
            days=self._settings.refresh_token_expire_days
        )
        await self._refresh_tokens.create(user.id, hash_token(raw_refresh), expires)
        return TokenPair(access_token=access, refresh_token=raw_refresh)
```

- [ ] **Step 4: Rodar (passa)**

Run: `pytest tests/unit/test_auth_service.py -v && mypy app/services/auth_service.py`
Expected: PASS; mypy limpo.

- [ ] **Step 5: Commit**

```bash
git add app/services/auth_service.py tests/unit/test_auth_service.py
git commit -m "feat: AuthService (registro, login, refresh, logout)"
```

---

## Task 9: UserService e NotificationService

**Files:**
- Create: `app/services/user_service.py`, `app/services/notification_service.py`
- Test: `tests/unit/test_user_service.py`, `tests/unit/test_notification_service.py`

**Interfaces:**
- Consumes: `UserRepository`, `NotificationRepository`, exceções.
- Produces:
  - `class UserService(users: UserRepository)`:
    - `async def list_all(self) -> list[User]`
    - `async def set_role(self, user_id: UUID, role: Role) -> User` — `NotFoundError` se usuário não existe.
  - `class NotificationService(notifications: NotificationRepository)`:
    - `async def list_for(self, recipient_id: UUID) -> list[Notification]`
    - `async def mark_read(self, notification_id: UUID, recipient_id: UUID) -> Notification` — `NotFoundError` se não existe; `PermissionDeniedError` se pertence a outro destinatário.

- [ ] **Step 1: Escrever os testes**

```python
# tests/unit/test_user_service.py
import pytest

from app.core.exceptions import NotFoundError
from app.domain import Role
from app.services.user_service import UserService
from tests.fakes import FakeUserRepository


async def test_set_role_promotes_viewer_to_editor() -> None:
    repo = FakeUserRepository()
    user = await repo.create("a@b.com", "h", Role.VIEWER)
    service = UserService(repo)

    updated = await service.set_role(user.id, Role.EDITOR)

    assert updated.role == Role.EDITOR


async def test_set_role_unknown_user_raises_not_found() -> None:
    from uuid import uuid4

    service = UserService(FakeUserRepository())

    with pytest.raises(NotFoundError):
        await service.set_role(uuid4(), Role.EDITOR)
```

```python
# tests/unit/test_notification_service.py
import pytest
from uuid import uuid4

from app.core.exceptions import PermissionDeniedError
from app.services.notification_service import NotificationService
from tests.fakes import FakeNotificationRepository


async def test_mark_read_sets_flag() -> None:
    repo = FakeNotificationRepository()
    admin_id = uuid4()
    note = await repo.create(admin_id, uuid4(), "novo chamado")
    service = NotificationService(repo)

    updated = await service.mark_read(note.id, admin_id)

    assert updated.is_read is True


async def test_mark_read_other_recipient_raises_permission() -> None:
    repo = FakeNotificationRepository()
    note = await repo.create(uuid4(), uuid4(), "msg")
    service = NotificationService(repo)

    with pytest.raises(PermissionDeniedError):
        await service.mark_read(note.id, uuid4())
```

- [ ] **Step 2: Rodar (falha)**

Run: `pytest tests/unit/test_user_service.py tests/unit/test_notification_service.py -v`
Expected: FAIL com `ModuleNotFoundError`.

- [ ] **Step 3: Implementar os services**

```python
# app/services/user_service.py
"""Regra de negócio de gestão de usuários."""

from uuid import UUID

from app.core.exceptions import NotFoundError
from app.domain import Role, User
from app.repositories.protocols import UserRepository


class UserService:
    def __init__(self, users: UserRepository) -> None:
        self._users = users

    async def list_all(self) -> list[User]:
        """Lista todos os usuários."""
        return await self._users.list_all()

    async def set_role(self, user_id: UUID, role: Role) -> User:
        """Altera o papel de um usuário.

        Raises:
            NotFoundError: Se o usuário não existir.
        """
        if await self._users.get_by_id(user_id) is None:
            raise NotFoundError("usuário não encontrado")
        return await self._users.set_role(user_id, role)
```

```python
# app/services/notification_service.py
"""Regra de negócio de notificações."""

from uuid import UUID

from app.core.exceptions import NotFoundError, PermissionDeniedError
from app.domain import Notification
from app.repositories.protocols import NotificationRepository


class NotificationService:
    def __init__(self, notifications: NotificationRepository) -> None:
        self._notifications = notifications

    async def list_for(self, recipient_id: UUID) -> list[Notification]:
        """Lista as notificações de um destinatário."""
        return await self._notifications.list_for_recipient(recipient_id)

    async def mark_read(
        self, notification_id: UUID, recipient_id: UUID
    ) -> Notification:
        """Marca uma notificação como lida.

        Raises:
            NotFoundError: Se a notificação não existir.
            PermissionDeniedError: Se pertencer a outro destinatário.
        """
        owned = await self._notifications.list_for_recipient(recipient_id)
        target = next((n for n in owned if n.id == notification_id), None)
        if target is None:
            all_recipients_note = notification_id
            raise _not_found_or_forbidden(all_recipients_note)
        return await self._notifications.mark_read(notification_id)


def _not_found_or_forbidden(_: UUID) -> Exception:
    # A notificação não está entre as do destinatário: negar acesso sem vazar
    # existência de recursos de terceiros.
    return PermissionDeniedError("notificação inacessível")
```

> Nota: se preferir distinguir 404 de 403, adicione `get_by_id` ao `NotificationRepository`. Para este projeto de estudo tratamos "não é sua" como `PermissionDeniedError` e mantemos `NotFoundError` importado para uso futuro em outros services. Para evitar import não usado, remova `NotFoundError` do import se o `ruff` sinalizar `F401`.

- [ ] **Step 4: Ajustar import se necessário e rodar (passa)**

Se o `ruff` acusar `F401` para `NotFoundError` em `notification_service.py`, remova-o do import.

Run: `pytest tests/unit/test_user_service.py tests/unit/test_notification_service.py -v && ruff check app/services && mypy app/services`
Expected: PASS; ruff/mypy limpos.

- [ ] **Step 5: Commit**

```bash
git add app/services/user_service.py app/services/notification_service.py tests/unit/test_user_service.py tests/unit/test_notification_service.py
git commit -m "feat: UserService e NotificationService"
```

---

## Task 10: MedicationService (decisão de escrita por papel)

**Files:**
- Create: `app/services/medication_service.py`
- Test: `tests/unit/test_medication_service.py`

**Interfaces:**
- Consumes: `MedicationRepository`, `TicketRepository` (Task 6), `TaskDispatcher` (definido aqui como Protocol), `User`, `MedicationData`, exceções.
- Produces:
  - `class TaskDispatcher(Protocol)`: `def enqueue_notify_admins(self, ticket_id: UUID) -> None`; `def enqueue_apply_ticket(self, ticket_id: UUID) -> None`.
  - `WriteOutcome` dataclass: `applied: Medication | None`, `ticket_id: UUID | None`.
  - `class MedicationService(medications, tickets, dispatcher)`:
    - `async def get(self, medication_id: str) -> Medication` — `NotFoundError` se não existe.
    - `async def search(self, query: str | None, offset: int, limit: int) -> list[Medication]`
    - `async def create(self, data: MedicationData, actor: User) -> WriteOutcome`
    - `async def update(self, medication_id: str, data: MedicationData, actor: User) -> WriteOutcome`
    - `async def delete(self, medication_id: str, actor: User) -> WriteOutcome`
    - Regra: se `actor.role in {ADMIN, EDITOR}` → executa direto e retorna `WriteOutcome(applied=..., ticket_id=None)` (delete retorna `applied=None`, `ticket_id=None`). Se `VIEWER` → cria ticket, chama `dispatcher.enqueue_notify_admins(ticket.id)` e retorna `WriteOutcome(applied=None, ticket_id=ticket.id)`. `update`/`delete` de `VIEWER` validam que o medicamento existe antes de abrir o chamado (`NotFoundError` caso contrário).

- [ ] **Step 1: Escrever os testes**

```python
# tests/unit/test_medication_service.py
from datetime import datetime, timezone
from uuid import uuid4

import pytest

from app.core.exceptions import NotFoundError
from app.domain import MedicationData, Role, TicketStatus, User
from app.services.medication_service import MedicationService
from tests.fakes import (
    FakeDispatcher,
    FakeMedicationRepository,
    FakeTicketRepository,
)


def _user(role: Role) -> User:
    return User(uuid4(), "a@b.com", "h", role, True, datetime.now(timezone.utc))


def _data() -> MedicationData:
    return MedicationData("Dipirona", "analgésico", "Lab X", "dipirona")


@pytest.fixture
def service() -> MedicationService:
    return MedicationService(
        FakeMedicationRepository(), FakeTicketRepository(), FakeDispatcher()
    )


@pytest.mark.parametrize("role", [Role.ADMIN, Role.EDITOR])
async def test_create_applies_directly_for_writer_roles(
    role: Role, service: MedicationService
) -> None:
    outcome = await service.create(_data(), _user(role))

    assert outcome.ticket_id is None
    assert outcome.applied is not None
    assert outcome.applied.nome == "Dipirona"


async def test_create_by_viewer_opens_ticket_and_notifies() -> None:
    dispatcher = FakeDispatcher()
    service = MedicationService(
        FakeMedicationRepository(), FakeTicketRepository(), dispatcher
    )

    outcome = await service.create(_data(), _user(Role.VIEWER))

    assert outcome.applied is None
    assert outcome.ticket_id is not None
    assert dispatcher.notified == [outcome.ticket_id]


async def test_viewer_ticket_is_pending() -> None:
    tickets = FakeTicketRepository()
    service = MedicationService(FakeMedicationRepository(), tickets, FakeDispatcher())

    outcome = await service.create(_data(), _user(Role.VIEWER))

    ticket = await tickets.get(outcome.ticket_id)  # type: ignore[arg-type]
    assert ticket is not None
    assert ticket.status == TicketStatus.PENDING


async def test_update_missing_medication_raises_not_found(
    service: MedicationService,
) -> None:
    with pytest.raises(NotFoundError):
        await service.update("inexistente", _data(), _user(Role.ADMIN))


async def test_viewer_update_missing_medication_raises_before_ticket() -> None:
    tickets = FakeTicketRepository()
    service = MedicationService(FakeMedicationRepository(), tickets, FakeDispatcher())

    with pytest.raises(NotFoundError):
        await service.update("inexistente", _data(), _user(Role.VIEWER))
    assert await tickets.list_all() == []
```

- [ ] **Step 2: Rodar (falha)**

Run: `pytest tests/unit/test_medication_service.py -v`
Expected: FAIL com `ModuleNotFoundError`.

- [ ] **Step 3: Implementar `app/services/medication_service.py`**

```python
"""Regra de negócio de medicamentos, incluindo a decisão de escrita por papel."""

from dataclasses import dataclass
from typing import Protocol
from uuid import UUID

from app.core.exceptions import NotFoundError
from app.domain import (
    Medication,
    MedicationData,
    Role,
    TicketAction,
    User,
)
from app.repositories.protocols import MedicationRepository, TicketRepository


class TaskDispatcher(Protocol):
    def enqueue_notify_admins(self, ticket_id: UUID) -> None: ...
    def enqueue_apply_ticket(self, ticket_id: UUID) -> None: ...


@dataclass(frozen=True)
class WriteOutcome:
    applied: Medication | None
    ticket_id: UUID | None


_DIRECT_WRITE_ROLES = {Role.ADMIN, Role.EDITOR}


class MedicationService:
    def __init__(
        self,
        medications: MedicationRepository,
        tickets: TicketRepository,
        dispatcher: TaskDispatcher,
    ) -> None:
        self._medications = medications
        self._tickets = tickets
        self._dispatcher = dispatcher

    async def get(self, medication_id: str) -> Medication:
        """Retorna um medicamento.

        Raises:
            NotFoundError: Se não existir.
        """
        med = await self._medications.get(medication_id)
        if med is None:
            raise NotFoundError("medicamento não encontrado")
        return med

    async def search(
        self, query: str | None, offset: int, limit: int
    ) -> list[Medication]:
        """Busca medicamentos com paginação."""
        return await self._medications.search(query, offset, limit)

    async def create(self, data: MedicationData, actor: User) -> WriteOutcome:
        """Cria um medicamento diretamente ou abre chamado, conforme o papel."""
        if actor.role in _DIRECT_WRITE_ROLES:
            med = await self._medications.create(data)
            return WriteOutcome(applied=med, ticket_id=None)
        return await self._open_ticket(
            TicketAction.CREATE, None, _payload(data), actor
        )

    async def update(
        self, medication_id: str, data: MedicationData, actor: User
    ) -> WriteOutcome:
        """Edita um medicamento diretamente ou abre chamado, conforme o papel."""
        await self.get(medication_id)  # garante existência (NotFoundError)
        if actor.role in _DIRECT_WRITE_ROLES:
            med = await self._medications.update(medication_id, data)
            return WriteOutcome(applied=med, ticket_id=None)
        return await self._open_ticket(
            TicketAction.UPDATE, medication_id, _payload(data), actor
        )

    async def delete(self, medication_id: str, actor: User) -> WriteOutcome:
        """Remove um medicamento diretamente ou abre chamado, conforme o papel."""
        await self.get(medication_id)
        if actor.role in _DIRECT_WRITE_ROLES:
            await self._medications.delete(medication_id)
            return WriteOutcome(applied=None, ticket_id=None)
        return await self._open_ticket(
            TicketAction.DELETE, medication_id, {}, actor
        )

    async def _open_ticket(
        self,
        action: TicketAction,
        medication_id: str | None,
        payload: dict[str, object],
        actor: User,
    ) -> WriteOutcome:
        ticket = await self._tickets.create(action, medication_id, payload, actor.id)
        self._dispatcher.enqueue_notify_admins(ticket.id)
        return WriteOutcome(applied=None, ticket_id=ticket.id)


def _payload(data: MedicationData) -> dict[str, object]:
    return {
        "nome": data.nome,
        "descricao": data.descricao,
        "laboratorio": data.laboratorio,
        "composicao": data.composicao,
    }
```

- [ ] **Step 4: Rodar (passa)**

Run: `pytest tests/unit/test_medication_service.py -v && mypy app/services/medication_service.py`
Expected: PASS; mypy limpo.

- [ ] **Step 5: Commit**

```bash
git add app/services/medication_service.py tests/unit/test_medication_service.py
git commit -m "feat: MedicationService com decisão de escrita por papel"
```

---

## Task 11: TicketService

**Files:**
- Create: `app/services/ticket_service.py`
- Test: `tests/unit/test_ticket_service.py`

**Interfaces:**
- Consumes: `TicketRepository`, `TaskDispatcher` (Task 10), `User`, `Role`, `TicketStatus`, exceções.
- Produces:
  - `class TicketService(tickets: TicketRepository, dispatcher: TaskDispatcher)`:
    - `async def list_for(self, actor: User) -> list[Ticket]` — admin vê todos; demais veem apenas os seus.
    - `async def get_for(self, ticket_id: UUID, actor: User) -> Ticket` — `NotFoundError` se não existe; `PermissionDeniedError` se não é do autor nem admin.
    - `async def approve(self, ticket_id: UUID, admin: User) -> Ticket` — só status `PENDING`; seta `APPROVED`, chama `dispatcher.enqueue_apply_ticket`; `ConflictError` se não está pendente.
    - `async def reject(self, ticket_id: UUID, admin: User, reason: str) -> Ticket` — só `PENDING`; seta `REJECTED` com motivo.

- [ ] **Step 1: Escrever os testes**

```python
# tests/unit/test_ticket_service.py
from datetime import datetime, timezone
from uuid import uuid4

import pytest

from app.core.exceptions import ConflictError, PermissionDeniedError
from app.domain import Role, TicketAction, TicketStatus, User
from app.services.ticket_service import TicketService
from tests.fakes import FakeDispatcher, FakeTicketRepository


def _user(role: Role) -> User:
    return User(uuid4(), "a@b.com", "h", role, True, datetime.now(timezone.utc))


async def test_list_for_admin_returns_all() -> None:
    tickets = FakeTicketRepository()
    await tickets.create(TicketAction.CREATE, None, {}, uuid4())
    await tickets.create(TicketAction.CREATE, None, {}, uuid4())
    service = TicketService(tickets, FakeDispatcher())

    result = await service.list_for(_user(Role.ADMIN))

    assert len(result) == 2


async def test_list_for_viewer_returns_only_own() -> None:
    tickets = FakeTicketRepository()
    viewer = _user(Role.VIEWER)
    await tickets.create(TicketAction.CREATE, None, {}, viewer.id)
    await tickets.create(TicketAction.CREATE, None, {}, uuid4())
    service = TicketService(tickets, FakeDispatcher())

    result = await service.list_for(viewer)

    assert len(result) == 1
    assert result[0].requested_by == viewer.id


async def test_approve_sets_status_and_enqueues_apply() -> None:
    tickets = FakeTicketRepository()
    dispatcher = FakeDispatcher()
    ticket = await tickets.create(TicketAction.CREATE, None, {}, uuid4())
    service = TicketService(tickets, dispatcher)

    approved = await service.approve(ticket.id, _user(Role.ADMIN))

    assert approved.status == TicketStatus.APPROVED
    assert dispatcher.applied == [ticket.id]


async def test_approve_non_pending_raises_conflict() -> None:
    tickets = FakeTicketRepository()
    ticket = await tickets.create(TicketAction.CREATE, None, {}, uuid4())
    service = TicketService(tickets, FakeDispatcher())
    admin = _user(Role.ADMIN)
    await service.approve(ticket.id, admin)

    with pytest.raises(ConflictError):
        await service.approve(ticket.id, admin)


async def test_reject_records_reason() -> None:
    tickets = FakeTicketRepository()
    ticket = await tickets.create(TicketAction.CREATE, None, {}, uuid4())
    service = TicketService(tickets, FakeDispatcher())

    rejected = await service.reject(ticket.id, _user(Role.ADMIN), "dados incorretos")

    assert rejected.status == TicketStatus.REJECTED
    assert rejected.review_reason == "dados incorretos"


async def test_get_for_other_user_raises_permission() -> None:
    tickets = FakeTicketRepository()
    ticket = await tickets.create(TicketAction.CREATE, None, {}, uuid4())
    service = TicketService(tickets, FakeDispatcher())

    with pytest.raises(PermissionDeniedError):
        await service.get_for(ticket.id, _user(Role.VIEWER))
```

- [ ] **Step 2: Rodar (falha)**

Run: `pytest tests/unit/test_ticket_service.py -v`
Expected: FAIL com `ModuleNotFoundError`.

- [ ] **Step 3: Implementar `app/services/ticket_service.py`**

```python
"""Regra de negócio dos chamados de aprovação."""

from uuid import UUID

from app.core.exceptions import (
    ConflictError,
    NotFoundError,
    PermissionDeniedError,
)
from app.domain import Role, Ticket, TicketStatus, User
from app.repositories.protocols import TicketRepository
from app.services.medication_service import TaskDispatcher


class TicketService:
    def __init__(self, tickets: TicketRepository, dispatcher: TaskDispatcher) -> None:
        self._tickets = tickets
        self._dispatcher = dispatcher

    async def list_for(self, actor: User) -> list[Ticket]:
        """Lista chamados: todos para admin, apenas os próprios para os demais."""
        if actor.role == Role.ADMIN:
            return await self._tickets.list_all()
        return await self._tickets.list_by_requester(actor.id)

    async def get_for(self, ticket_id: UUID, actor: User) -> Ticket:
        """Retorna um chamado acessível ao ator.

        Raises:
            NotFoundError: Se o chamado não existir.
            PermissionDeniedError: Se não pertencer ao ator e ele não for admin.
        """
        ticket = await self._tickets.get(ticket_id)
        if ticket is None:
            raise NotFoundError("chamado não encontrado")
        if actor.role != Role.ADMIN and ticket.requested_by != actor.id:
            raise PermissionDeniedError("chamado inacessível")
        return ticket

    async def approve(self, ticket_id: UUID, admin: User) -> Ticket:
        """Aprova um chamado pendente e enfileira a aplicação.

        Raises:
            ConflictError: Se o chamado não estiver PENDING.
        """
        ticket = await self._require_pending(ticket_id)
        updated = await self._tickets.set_status(
            ticket.id, TicketStatus.APPROVED, reviewed_by=admin.id
        )
        self._dispatcher.enqueue_apply_ticket(updated.id)
        return updated

    async def reject(self, ticket_id: UUID, admin: User, reason: str) -> Ticket:
        """Rejeita um chamado pendente com um motivo.

        Raises:
            ConflictError: Se o chamado não estiver PENDING.
        """
        ticket = await self._require_pending(ticket_id)
        return await self._tickets.set_status(
            ticket.id, TicketStatus.REJECTED,
            reviewed_by=admin.id, review_reason=reason,
        )

    async def _require_pending(self, ticket_id: UUID) -> Ticket:
        ticket = await self._tickets.get(ticket_id)
        if ticket is None:
            raise NotFoundError("chamado não encontrado")
        if ticket.status != TicketStatus.PENDING:
            raise ConflictError("chamado já foi revisado")
        return ticket
```

- [ ] **Step 4: Rodar (passa)**

Run: `pytest tests/unit/test_ticket_service.py -v && mypy app/services/ticket_service.py`
Expected: PASS; mypy limpo.

- [ ] **Step 5: Commit**

```bash
git add app/services/ticket_service.py tests/unit/test_ticket_service.py
git commit -m "feat: TicketService (listar, aprovar, rejeitar)"
```

---

## Task 12: Persistência Postgres — Base, engine e modelos ORM + migração

**Files:**
- Create: `app/db/postgres.py`
- Create: `app/models/user.py`, `app/models/refresh_token.py`, `app/models/ticket.py`, `app/models/notification.py`
- Create: `alembic.ini`, `alembic/env.py`, `alembic/script.py.mako`, `alembic/versions/0001_initial.py`
- Test: `tests/integration/test_migrations.py`

**Interfaces:**
- Consumes: `Settings`, enums de `app.domain`.
- Produces:
  - `Base` (DeclarativeBase) em `app/db/postgres.py`.
  - `create_engine(settings) -> AsyncEngine`, `create_sessionmaker(engine) -> async_sessionmaker[AsyncSession]`.
  - Modelos ORM `UserModel`, `RefreshTokenModel`, `TicketModel`, `NotificationModel` (tabelas `users`, `refresh_tokens`, `tickets`, `notifications`).
  - Migração inicial que cria as quatro tabelas.

- [ ] **Step 1: Escrever o teste de migração (integration)**

```python
# tests/integration/test_migrations.py
import pytest
from sqlalchemy import create_engine, inspect


@pytest.mark.integration
def test_migration_creates_all_tables() -> None:
    # Requer Postgres em localhost:5432 e migração aplicada:
    #   alembic upgrade head
    engine = create_engine("postgresql+psycopg://meds:meds@localhost:5432/meds")
    tables = set(inspect(engine).get_table_names())

    assert {"users", "refresh_tokens", "tickets", "notifications"} <= tables
```

- [ ] **Step 2: Implementar `app/db/postgres.py`**

```python
"""Configuração do SQLAlchemy async para Postgres."""

from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase

from app.core.config import Settings


class Base(DeclarativeBase):
    """Base declarativa de todos os modelos ORM."""


def create_engine(settings: Settings) -> AsyncEngine:
    """Cria o engine async a partir da configuração."""
    return create_async_engine(settings.database_url, future=True)


def create_sessionmaker(
    engine: AsyncEngine,
) -> async_sessionmaker[AsyncSession]:
    """Cria a fábrica de sessões async."""
    return async_sessionmaker(engine, expire_on_commit=False)
```

- [ ] **Step 3: Implementar os modelos ORM**

```python
# app/models/user.py
import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, Enum, String, func
from sqlalchemy.dialects.postgresql import UUID as PgUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.postgres import Base
from app.domain import Role


class UserModel(Base):
    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(
        PgUUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    hashed_password: Mapped[str] = mapped_column(String(255))
    role: Mapped[Role] = mapped_column(Enum(Role, name="role"), default=Role.VIEWER)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
```

```python
# app/models/refresh_token.py
import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, String, func
from sqlalchemy.dialects.postgresql import UUID as PgUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.postgres import Base


class RefreshTokenModel(Base):
    __tablename__ = "refresh_tokens"

    id: Mapped[uuid.UUID] = mapped_column(
        PgUUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        PgUUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    revoked: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
```

```python
# app/models/ticket.py
import uuid
from datetime import datetime

from sqlalchemy import DateTime, Enum, ForeignKey, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PgUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.postgres import Base
from app.domain import TicketAction, TicketStatus


class TicketModel(Base):
    __tablename__ = "tickets"

    id: Mapped[uuid.UUID] = mapped_column(
        PgUUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    action: Mapped[TicketAction] = mapped_column(Enum(TicketAction, name="ticket_action"))
    medication_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    payload: Mapped[dict[str, object]] = mapped_column(JSONB, default=dict)
    status: Mapped[TicketStatus] = mapped_column(
        Enum(TicketStatus, name="ticket_status"), default=TicketStatus.PENDING
    )
    requested_by: Mapped[uuid.UUID] = mapped_column(
        PgUUID(as_uuid=True), ForeignKey("users.id"), index=True
    )
    reviewed_by: Mapped[uuid.UUID | None] = mapped_column(
        PgUUID(as_uuid=True), ForeignKey("users.id"), nullable=True
    )
    review_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
```

```python
# app/models/notification.py
import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Text, func
from sqlalchemy.dialects.postgresql import UUID as PgUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.postgres import Base


class NotificationModel(Base):
    __tablename__ = "notifications"

    id: Mapped[uuid.UUID] = mapped_column(
        PgUUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    recipient_id: Mapped[uuid.UUID] = mapped_column(
        PgUUID(as_uuid=True), ForeignKey("users.id"), index=True
    )
    ticket_id: Mapped[uuid.UUID] = mapped_column(
        PgUUID(as_uuid=True), ForeignKey("tickets.id")
    )
    message: Mapped[str] = mapped_column(Text)
    is_read: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
```

- [ ] **Step 4: Inicializar Alembic e configurar `alembic/env.py`**

Run: `alembic init alembic` (gera `alembic.ini`, `alembic/env.py`, `alembic/script.py.mako`, `alembic/versions/`).

Depois edite `alembic/env.py` para usar a `Base` e importar os modelos (metadata alvo):

```python
# alembic/env.py (trecho relevante — substituir target_metadata e a URL)
from logging.config import fileConfig

from alembic import context
from sqlalchemy import engine_from_config, pool

from app.core.config import get_settings
from app.db.postgres import Base
from app.models import notification, refresh_token, ticket, user  # noqa: F401

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata

# URL síncrona para o Alembic (psycopg), derivada da async:
_async_url = get_settings().database_url
config.set_main_option(
    "sqlalchemy.url", _async_url.replace("+asyncpg", "+psycopg")
)


def run_migrations_offline() -> None:
    context.configure(
        url=config.get_main_option("sqlalchemy.url"),
        target_metadata=target_metadata,
        literal_binds=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    with connectable.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
```

> Adicione `psycopg[binary]>=3.1` às dependências (`pyproject.toml`) — usado pelo Alembic (síncrono) e pelo worker Celery. Rode `uv pip install -e ".[all]"`.

- [ ] **Step 5: Gerar e revisar a migração inicial**

Run (com Postgres no ar): `docker-compose up -d postgres && DATABASE_URL=postgresql+asyncpg://meds:meds@localhost:5432/meds ELASTICSEARCH_URL=http://localhost:9200 REDIS_URL=redis://localhost:6379/0 JWT_SECRET=$(python -c "print('s'*32)") alembic revision --autogenerate -m "initial"`

Renomeie o arquivo gerado para `alembic/versions/0001_initial.py`. Revise que ele cria `users`, `refresh_tokens`, `tickets`, `notifications` e os tipos enum.

- [ ] **Step 6: Aplicar e rodar o teste de integração**

Run: `alembic upgrade head && pytest tests/integration/test_migrations.py -v -m integration`
Expected: PASS.

- [ ] **Step 7: Commit**

```bash
git add app/db/postgres.py app/models alembic.ini alembic pyproject.toml tests/integration/test_migrations.py
git commit -m "feat: modelos ORM Postgres e migração inicial (Alembic)"
```

---

## Task 13: Repositórios Postgres (User, RefreshToken, Ticket, Notification)

**Files:**
- Create: `app/repositories/user_repo.py`, `app/repositories/refresh_token_repo.py`, `app/repositories/ticket_repo.py`, `app/repositories/notification_repo.py`
- Test: `tests/integration/test_pg_repositories.py`

**Interfaces:**
- Consumes: `AsyncSession`, modelos ORM (Task 12), entidades de domínio, Protocols (Task 6).
- Produces: `PgUserRepository`, `PgRefreshTokenRepository`, `PgTicketRepository`, `PgNotificationRepository`, cada um recebendo `session: AsyncSession` no construtor e implementando o Protocol correspondente. Cada repo mapeia ORM → dataclass de domínio via função `_to_domain`.

- [ ] **Step 1: Escrever o teste de integração (User repo)**

```python
# tests/integration/test_pg_repositories.py
import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.db.postgres import create_engine, create_sessionmaker
from app.domain import Role
from app.repositories.user_repo import PgUserRepository


@pytest_asyncio.fixture
async def session() -> AsyncSession:
    engine = create_engine(get_settings())
    maker = create_sessionmaker(engine)
    async with maker() as s:
        yield s
        await s.rollback()
    await engine.dispose()


@pytest.mark.integration
async def test_create_and_get_user_by_email(session: AsyncSession) -> None:
    repo = PgUserRepository(session)

    created = await repo.create("int@b.com", "hash", Role.VIEWER)
    await session.commit()

    fetched = await repo.get_by_email("int@b.com")
    assert fetched is not None
    assert fetched.id == created.id
    assert fetched.role == Role.VIEWER
```

- [ ] **Step 2: Implementar `PgUserRepository`**

```python
# app/repositories/user_repo.py
"""Repositório de usuários sobre Postgres."""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain import Role, User
from app.models.user import UserModel


def _to_domain(row: UserModel) -> User:
    return User(
        id=row.id,
        email=row.email,
        hashed_password=row.hashed_password,
        role=row.role,
        is_active=row.is_active,
        created_at=row.created_at,
    )


class PgUserRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_by_email(self, email: str) -> User | None:
        row = await self._session.scalar(
            select(UserModel).where(UserModel.email == email)
        )
        return _to_domain(row) if row else None

    async def get_by_id(self, user_id: UUID) -> User | None:
        row = await self._session.get(UserModel, user_id)
        return _to_domain(row) if row else None

    async def create(self, email: str, hashed_password: str, role: Role) -> User:
        row = UserModel(email=email, hashed_password=hashed_password, role=role)
        self._session.add(row)
        await self._session.flush()
        return _to_domain(row)

    async def list_all(self) -> list[User]:
        rows = await self._session.scalars(select(UserModel))
        return [_to_domain(r) for r in rows]

    async def set_role(self, user_id: UUID, role: Role) -> User:
        row = await self._session.get(UserModel, user_id)
        if row is None:
            raise KeyError(user_id)
        row.role = role
        await self._session.flush()
        return _to_domain(row)

    async def list_admin_ids(self) -> list[UUID]:
        rows = await self._session.scalars(
            select(UserModel.id).where(UserModel.role == Role.ADMIN)
        )
        return list(rows)
```

- [ ] **Step 3: Implementar `PgRefreshTokenRepository`**

```python
# app/repositories/refresh_token_repo.py
"""Repositório de refresh tokens sobre Postgres."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain import RefreshTokenRecord
from app.models.refresh_token import RefreshTokenModel


class PgRefreshTokenRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def create(
        self, user_id: UUID, token_hash: str, expires_at: datetime
    ) -> None:
        self._session.add(
            RefreshTokenModel(
                user_id=user_id, token_hash=token_hash, expires_at=expires_at
            )
        )
        await self._session.flush()

    async def get_active(self, token_hash: str) -> RefreshTokenRecord | None:
        row = await self._session.scalar(
            select(RefreshTokenModel).where(
                RefreshTokenModel.token_hash == token_hash,
                RefreshTokenModel.revoked.is_(False),
            )
        )
        if row is None:
            return None
        return RefreshTokenRecord(
            user_id=row.user_id,
            token_hash=row.token_hash,
            expires_at=row.expires_at,
            revoked=row.revoked,
        )

    async def revoke(self, token_hash: str) -> None:
        await self._session.execute(
            update(RefreshTokenModel)
            .where(RefreshTokenModel.token_hash == token_hash)
            .values(revoked=True)
        )
        await self._session.flush()
```

- [ ] **Step 4: Implementar `PgTicketRepository`**

```python
# app/repositories/ticket_repo.py
"""Repositório de chamados sobre Postgres."""

from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain import Ticket, TicketAction, TicketStatus
from app.models.ticket import TicketModel


def _to_domain(row: TicketModel) -> Ticket:
    return Ticket(
        id=row.id,
        action=row.action,
        medication_id=row.medication_id,
        payload=dict(row.payload),
        status=row.status,
        requested_by=row.requested_by,
        reviewed_by=row.reviewed_by,
        review_reason=row.review_reason,
        created_at=row.created_at,
        reviewed_at=row.reviewed_at,
    )


class PgTicketRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def create(
        self,
        action: TicketAction,
        medication_id: str | None,
        payload: dict[str, object],
        requested_by: UUID,
    ) -> Ticket:
        row = TicketModel(
            action=action,
            medication_id=medication_id,
            payload=payload,
            requested_by=requested_by,
        )
        self._session.add(row)
        await self._session.flush()
        return _to_domain(row)

    async def get(self, ticket_id: UUID) -> Ticket | None:
        row = await self._session.get(TicketModel, ticket_id)
        return _to_domain(row) if row else None

    async def list_all(self) -> list[Ticket]:
        rows = await self._session.scalars(
            select(TicketModel).order_by(TicketModel.created_at.desc())
        )
        return [_to_domain(r) for r in rows]

    async def list_by_requester(self, user_id: UUID) -> list[Ticket]:
        rows = await self._session.scalars(
            select(TicketModel)
            .where(TicketModel.requested_by == user_id)
            .order_by(TicketModel.created_at.desc())
        )
        return [_to_domain(r) for r in rows]

    async def set_status(
        self,
        ticket_id: UUID,
        status: TicketStatus,
        reviewed_by: UUID | None = None,
        review_reason: str | None = None,
    ) -> Ticket:
        row = await self._session.get(TicketModel, ticket_id)
        if row is None:
            raise KeyError(ticket_id)
        row.status = status
        if reviewed_by is not None:
            row.reviewed_by = reviewed_by
            row.reviewed_at = datetime.now(timezone.utc)
        if review_reason is not None:
            row.review_reason = review_reason
        await self._session.flush()
        return _to_domain(row)
```

- [ ] **Step 5: Implementar `PgNotificationRepository`**

```python
# app/repositories/notification_repo.py
"""Repositório de notificações sobre Postgres."""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain import Notification
from app.models.notification import NotificationModel


def _to_domain(row: NotificationModel) -> Notification:
    return Notification(
        id=row.id,
        recipient_id=row.recipient_id,
        ticket_id=row.ticket_id,
        message=row.message,
        is_read=row.is_read,
        created_at=row.created_at,
    )


class PgNotificationRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def create(
        self, recipient_id: UUID, ticket_id: UUID, message: str
    ) -> Notification:
        row = NotificationModel(
            recipient_id=recipient_id, ticket_id=ticket_id, message=message
        )
        self._session.add(row)
        await self._session.flush()
        return _to_domain(row)

    async def list_for_recipient(self, recipient_id: UUID) -> list[Notification]:
        rows = await self._session.scalars(
            select(NotificationModel)
            .where(NotificationModel.recipient_id == recipient_id)
            .order_by(NotificationModel.created_at.desc())
        )
        return [_to_domain(r) for r in rows]

    async def mark_read(self, notification_id: UUID) -> Notification:
        row = await self._session.get(NotificationModel, notification_id)
        if row is None:
            raise KeyError(notification_id)
        row.is_read = True
        await self._session.flush()
        return _to_domain(row)
```

- [ ] **Step 6: Rodar (integração + mypy)**

Run: `docker-compose up -d postgres && alembic upgrade head && pytest tests/integration/test_pg_repositories.py -v -m integration && mypy app/repositories`
Expected: PASS; mypy limpo.

- [ ] **Step 7: Commit**

```bash
git add app/repositories/user_repo.py app/repositories/refresh_token_repo.py app/repositories/ticket_repo.py app/repositories/notification_repo.py tests/integration/test_pg_repositories.py
git commit -m "feat: repositórios Postgres (user, refresh, ticket, notification)"
```

---

## Task 14: Cliente Elasticsearch e repositório de medicamentos

**Files:**
- Create: `app/db/elasticsearch.py`
- Create: `app/repositories/medication_repo.py`
- Test: `tests/integration/test_es_medication_repo.py`

**Interfaces:**
- Consumes: `Settings`, `AsyncElasticsearch`, `Medication`, `MedicationData`.
- Produces:
  - `create_es_client(settings) -> AsyncElasticsearch`.
  - `async def ensure_index(client, index) -> None` — cria o índice com mapping se não existir.
  - `EsMedicationRepository(client: AsyncElasticsearch, index: str)` implementando `MedicationRepository`. Documentos guardam `created_at`/`updated_at` em ISO-8601; `_to_domain` converte de volta.

- [ ] **Step 1: Escrever o teste de integração**

```python
# tests/integration/test_es_medication_repo.py
import pytest
import pytest_asyncio
from elasticsearch import AsyncElasticsearch

from app.core.config import get_settings
from app.db.elasticsearch import create_es_client, ensure_index
from app.domain import MedicationData
from app.repositories.medication_repo import EsMedicationRepository


@pytest_asyncio.fixture
async def client() -> AsyncElasticsearch:
    es = create_es_client(get_settings())
    await ensure_index(es, "medications_test")
    yield es
    await es.indices.delete(index="medications_test", ignore_unavailable=True)
    await es.close()


@pytest.mark.integration
async def test_create_then_get_medication(client: AsyncElasticsearch) -> None:
    repo = EsMedicationRepository(client, "medications_test")

    created = await repo.create(
        MedicationData("Dipirona", "analgésico", "Lab X", "dipirona sódica")
    )
    await client.indices.refresh(index="medications_test")

    fetched = await repo.get(created.id)
    assert fetched is not None
    assert fetched.nome == "Dipirona"
```

- [ ] **Step 2: Implementar `app/db/elasticsearch.py`**

```python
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
```

- [ ] **Step 3: Implementar `app/repositories/medication_repo.py`**

```python
"""Repositório de medicamentos sobre Elasticsearch."""

from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from elasticsearch import AsyncElasticsearch, NotFoundError as EsNotFound

from app.domain import Medication, MedicationData


def _to_domain(doc_id: str, source: dict[str, Any]) -> Medication:
    return Medication(
        id=doc_id,
        nome=source["nome"],
        descricao=source["descricao"],
        laboratorio=source["laboratorio"],
        composicao=source["composicao"],
        created_at=datetime.fromisoformat(source["created_at"]),
        updated_at=datetime.fromisoformat(source["updated_at"]),
    )


class EsMedicationRepository:
    def __init__(self, client: AsyncElasticsearch, index: str) -> None:
        self._client = client
        self._index = index

    async def get(self, medication_id: str) -> Medication | None:
        try:
            resp = await self._client.get(index=self._index, id=medication_id)
        except EsNotFound:
            return None
        return _to_domain(resp["_id"], resp["_source"])

    async def search(
        self, query: str | None, offset: int, limit: int
    ) -> list[Medication]:
        body: dict[str, Any] = (
            {"match": {"nome": query}} if query else {"match_all": {}}
        )
        resp = await self._client.search(
            index=self._index, query=body, from_=offset, size=limit
        )
        return [_to_domain(h["_id"], h["_source"]) for h in resp["hits"]["hits"]]

    async def create(self, data: MedicationData) -> Medication:
        now = datetime.now(timezone.utc)
        med_id = str(uuid4())
        source = {
            "nome": data.nome,
            "descricao": data.descricao,
            "laboratorio": data.laboratorio,
            "composicao": data.composicao,
            "created_at": now.isoformat(),
            "updated_at": now.isoformat(),
        }
        await self._client.index(index=self._index, id=med_id, document=source)
        return _to_domain(med_id, source)

    async def update(self, medication_id: str, data: MedicationData) -> Medication:
        existing = await self.get(medication_id)
        if existing is None:
            raise KeyError(medication_id)
        now = datetime.now(timezone.utc)
        source = {
            "nome": data.nome,
            "descricao": data.descricao,
            "laboratorio": data.laboratorio,
            "composicao": data.composicao,
            "created_at": existing.created_at.isoformat(),
            "updated_at": now.isoformat(),
        }
        await self._client.index(index=self._index, id=medication_id, document=source)
        return _to_domain(medication_id, source)

    async def delete(self, medication_id: str) -> None:
        try:
            await self._client.delete(index=self._index, id=medication_id)
        except EsNotFound:
            return
```

- [ ] **Step 4: Rodar (integração + mypy)**

Run: `docker-compose up -d elasticsearch && pytest tests/integration/test_es_medication_repo.py -v -m integration && mypy app/repositories/medication_repo.py app/db/elasticsearch.py`
Expected: PASS; mypy limpo.

- [ ] **Step 5: Commit**

```bash
git add app/db/elasticsearch.py app/repositories/medication_repo.py tests/integration/test_es_medication_repo.py
git commit -m "feat: cliente Elasticsearch e repositório de medicamentos"
```

---

## Task 15: Celery — app, dispatcher, acesso síncrono e tasks

**Files:**
- Create: `app/tasks/celery_app.py`, `app/tasks/dispatcher.py`, `app/tasks/worker_data.py`, `app/tasks/ticket_tasks.py`
- Test: `tests/unit/test_ticket_tasks.py`

**Interfaces:**
- Consumes: `Settings`, enums/entidades de domínio, modelos ORM (para acesso síncrono), cliente ES síncrono.
- Produces:
  - `celery_app` (instância Celery configurada com `settings.redis_url`).
  - `CeleryTaskDispatcher` implementando `TaskDispatcher` (Task 10): enfileira as tasks por nome.
  - `worker_data.build_sync_session(settings) -> Session` e `build_sync_es(settings) -> Elasticsearch` (clientes síncronos).
  - Tasks:
    - `notify_admins_task(ticket_id: str) -> None`: carrega ticket, encontra admins, cria uma `Notification` por admin.
    - `apply_ticket_task(ticket_id: str) -> None`: carrega ticket `APPROVED`, aplica a ação no ES, seta ticket `APPLIED`; em erro, loga e seta `FAILED` (sem engolir exceção).
  - Ambas as tasks delegam a **funções puras testáveis** `_notify_admins(session, ticket_id)` e `_apply_ticket(session, es, index, ticket_id)`, que recebem as dependências por parâmetro.

- [ ] **Step 1: Escrever os testes das funções puras**

```python
# tests/unit/test_ticket_tasks.py
from datetime import datetime, timezone
from uuid import uuid4

import pytest

from app.domain import TicketAction, TicketStatus
from app.tasks.ticket_tasks import _apply_ticket, _notify_admins


class _FakeSyncTicketStore:
    def __init__(self, ticket: dict[str, object]) -> None:
        self.ticket = ticket
        self.status_updates: list[str] = []

    def get_ticket(self, ticket_id: str) -> dict[str, object] | None:
        return self.ticket if self.ticket["id"] == ticket_id else None

    def admin_ids(self) -> list[str]:
        return ["admin-1", "admin-2"]

    def add_notification(self, recipient_id: str, ticket_id: str, message: str) -> None:
        self.ticket.setdefault("notifications", []).append(recipient_id)  # type: ignore[attr-defined]

    def set_status(self, ticket_id: str, status: str) -> None:
        self.status_updates.append(status)


class _FakeEs:
    def __init__(self) -> None:
        self.indexed: list[str] = []
        self.deleted: list[str] = []

    def index(self, index: str, id: str, document: dict[str, object]) -> None:
        self.indexed.append(id)

    def delete(self, index: str, id: str) -> None:
        self.deleted.append(id)


def test_notify_admins_creates_one_notification_per_admin() -> None:
    store = _FakeSyncTicketStore(
        {"id": "t1", "action": "CREATE", "medication_id": None, "payload": {}}
    )

    _notify_admins(store, "t1")

    assert store.ticket["notifications"] == ["admin-1", "admin-2"]


def test_apply_ticket_create_indexes_and_marks_applied() -> None:
    store = _FakeSyncTicketStore(
        {
            "id": "t1",
            "action": "CREATE",
            "medication_id": None,
            "payload": {
                "nome": "Dipirona",
                "descricao": "d",
                "laboratorio": "l",
                "composicao": "c",
            },
            "status": "APPROVED",
        }
    )
    es = _FakeEs()

    _apply_ticket(store, es, "medications", "t1")

    assert len(es.indexed) == 1
    assert store.status_updates == ["APPLIED"]


def test_apply_ticket_delete_removes_and_marks_applied() -> None:
    store = _FakeSyncTicketStore(
        {
            "id": "t1",
            "action": "DELETE",
            "medication_id": "med-1",
            "payload": {},
            "status": "APPROVED",
        }
    )
    es = _FakeEs()

    _apply_ticket(store, es, "medications", "t1")

    assert es.deleted == ["med-1"]
    assert store.status_updates == ["APPLIED"]
```

- [ ] **Step 2: Rodar (falha)**

Run: `pytest tests/unit/test_ticket_tasks.py -v`
Expected: FAIL com `ModuleNotFoundError`.

- [ ] **Step 3: Implementar `celery_app.py` e `dispatcher.py`**

```python
# app/tasks/celery_app.py
"""Instância Celery configurada a partir das Settings."""

from celery import Celery

from app.core.config import get_settings

_settings = get_settings()
celery_app = Celery(
    "medicacoes",
    broker=_settings.redis_url,
    backend=_settings.redis_url,
)
celery_app.conf.task_default_queue = "default"
```

> Nota: aqui `get_settings()` é chamado no import do módulo do worker — aceitável porque é o ponto de entrada do processo Celery (composition root do worker), não uma dependência de biblioteca.

```python
# app/tasks/dispatcher.py
"""Dispatcher que enfileira tasks Celery (implementa TaskDispatcher)."""

from uuid import UUID

from app.tasks import ticket_tasks


class CeleryTaskDispatcher:
    def enqueue_notify_admins(self, ticket_id: UUID) -> None:
        ticket_tasks.notify_admins_task.delay(str(ticket_id))

    def enqueue_apply_ticket(self, ticket_id: UUID) -> None:
        ticket_tasks.apply_ticket_task.delay(str(ticket_id))
```

- [ ] **Step 4: Implementar `worker_data.py`**

```python
# app/tasks/worker_data.py
"""Acesso síncrono a Postgres/Elasticsearch para o worker Celery."""

from typing import Any

from elasticsearch import Elasticsearch
from sqlalchemy import create_engine, select, update
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings
from app.models.notification import NotificationModel
from app.models.ticket import TicketModel
from app.models.user import UserModel
from app.domain import Role


def build_sync_sessionmaker(settings: Settings) -> sessionmaker[Session]:
    """Cria o sessionmaker síncrono (psycopg) para o worker."""
    url = settings.database_url.replace("+asyncpg", "+psycopg")
    return sessionmaker(create_engine(url, future=True))


def build_sync_es(settings: Settings) -> Elasticsearch:
    """Cria o cliente Elasticsearch síncrono para o worker."""
    return Elasticsearch(hosts=[settings.elasticsearch_url])


class SyncTicketStore:
    """Acesso síncrono a chamados/usuários/notificações usado pelas tasks."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def get_ticket(self, ticket_id: str) -> dict[str, Any] | None:
        row = self._session.get(TicketModel, ticket_id)
        if row is None:
            return None
        return {
            "id": str(row.id),
            "action": row.action.value,
            "medication_id": row.medication_id,
            "payload": dict(row.payload),
            "status": row.status.value,
        }

    def admin_ids(self) -> list[str]:
        rows = self._session.scalars(
            select(UserModel.id).where(UserModel.role == Role.ADMIN)
        )
        return [str(r) for r in rows]

    def add_notification(
        self, recipient_id: str, ticket_id: str, message: str
    ) -> None:
        self._session.add(
            NotificationModel(
                recipient_id=recipient_id, ticket_id=ticket_id, message=message
            )
        )
        self._session.commit()

    def set_status(self, ticket_id: str, status: str) -> None:
        self._session.execute(
            update(TicketModel)
            .where(TicketModel.id == ticket_id)
            .values(status=status)
        )
        self._session.commit()
```

- [ ] **Step 5: Implementar `ticket_tasks.py`**

```python
# app/tasks/ticket_tasks.py
"""Tasks Celery de notificação e aplicação de chamados."""

import logging
from typing import Protocol

from elasticsearch import Elasticsearch

from app.core.config import get_settings
from app.domain import TicketAction, TicketStatus
from app.tasks.celery_app import celery_app
from app.tasks.worker_data import (
    SyncTicketStore,
    build_sync_es,
    build_sync_sessionmaker,
)

logger = logging.getLogger(__name__)


class _TicketStore(Protocol):
    def get_ticket(self, ticket_id: str) -> dict[str, object] | None: ...
    def admin_ids(self) -> list[str]: ...
    def add_notification(
        self, recipient_id: str, ticket_id: str, message: str
    ) -> None: ...
    def set_status(self, ticket_id: str, status: str) -> None: ...


class _EsClient(Protocol):
    def index(self, index: str, id: str, document: dict[str, object]) -> None: ...
    def delete(self, index: str, id: str) -> None: ...


def _notify_admins(store: _TicketStore, ticket_id: str) -> None:
    """Cria uma notificação para cada admin sobre um chamado."""
    ticket = store.get_ticket(ticket_id)
    if ticket is None:
        logger.warning("chamado %s não encontrado ao notificar", ticket_id)
        return
    message = f"Novo chamado {ticket['action']} aguardando aprovação"
    for admin_id in store.admin_ids():
        store.add_notification(admin_id, ticket_id, message)


def _apply_ticket(
    store: _TicketStore, es: _EsClient, index: str, ticket_id: str
) -> None:
    """Aplica no Elasticsearch a mudança de um chamado aprovado."""
    ticket = store.get_ticket(ticket_id)
    if ticket is None:
        logger.warning("chamado %s não encontrado ao aplicar", ticket_id)
        return
    try:
        action = TicketAction(ticket["action"])
        if action == TicketAction.DELETE:
            es.delete(index=index, id=str(ticket["medication_id"]))
        else:
            doc_id = str(ticket["medication_id"] or ticket_id)
            es.index(index=index, id=doc_id, document=dict(ticket["payload"]))
        store.set_status(ticket_id, TicketStatus.APPLIED.value)
    except Exception:
        logger.exception("falha ao aplicar chamado %s", ticket_id)
        store.set_status(ticket_id, TicketStatus.FAILED.value)
        raise


@celery_app.task(name="tickets.notify_admins")
def notify_admins_task(ticket_id: str) -> None:
    settings = get_settings()
    maker = build_sync_sessionmaker(settings)
    with maker() as session:
        _notify_admins(SyncTicketStore(session), ticket_id)


@celery_app.task(name="tickets.apply_ticket")
def apply_ticket_task(ticket_id: str) -> None:
    settings = get_settings()
    maker = build_sync_sessionmaker(settings)
    es: Elasticsearch = build_sync_es(settings)
    try:
        with maker() as session:
            _apply_ticket(
                SyncTicketStore(session), es, settings.medications_index, ticket_id
            )
    finally:
        es.close()
```

> Observação sobre o teste do CREATE: quando `action == CREATE`, o `medication_id` é `None`, então o documento é indexado com `id = ticket_id`. Para que o `id` do medicamento criado via chamado seja estável, o service já pode gerar um `id` e colocá-lo no `payload`; para este projeto de estudo, indexar com `ticket_id` é aceitável e mantém a rastreabilidade chamado→documento.

- [ ] **Step 6: Rodar (passa)**

Run: `pytest tests/unit/test_ticket_tasks.py -v && mypy app/tasks`
Expected: PASS; mypy limpo.

- [ ] **Step 7: Commit**

```bash
git add app/tasks tests/unit/test_ticket_tasks.py
git commit -m "feat: Celery app, dispatcher e tasks de chamado"
```

---

## Task 16: Dependências de DI e app factory

**Files:**
- Create: `app/core/dependencies.py`
- Create: `app/main.py`
- Test: `tests/api/test_health.py`

**Interfaces:**
- Consumes: tudo anterior.
- Produces:
  - Provedores DI (dependências FastAPI, todas usando `Depends`):
    - `get_settings_dep() -> Settings`
    - `get_session() -> AsyncIterator[AsyncSession]` (abre/fecha sessão; commit ao final se sem erro)
    - `get_es_client() -> AsyncIterator[AsyncElasticsearch]`
    - `get_user_repo(session) -> UserRepository`, e análogos para refresh/ticket/notification/medication.
    - `get_dispatcher() -> TaskDispatcher` (retorna `CeleryTaskDispatcher()`)
    - `get_auth_service(...)`, `get_user_service(...)`, `get_medication_service(...)`, `get_ticket_service(...)`, `get_notification_service(...)`
    - `get_current_user(...) -> User` (lê `Authorization: Bearer`, decodifica, busca usuário; `AuthError` se inválido/ inativo)
    - `require_admin(current) -> User` (`PermissionDeniedError` se não for admin)
  - `create_app() -> FastAPI` que registra handlers e routers, e um endpoint `GET /health` → `{"status": "ok"}`.

- [ ] **Step 1: Escrever o teste de health**

```python
# tests/api/test_health.py
from fastapi.testclient import TestClient

from app.main import create_app


def test_health_returns_ok() -> None:
    client = TestClient(create_app())

    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
```

- [ ] **Step 2: Rodar (falha)**

Run: `pytest tests/api/test_health.py -v`
Expected: FAIL com `ModuleNotFoundError`.

- [ ] **Step 3: Implementar `app/core/dependencies.py`**

```python
"""Provedores de injeção de dependência do FastAPI."""

from collections.abc import AsyncIterator
from functools import lru_cache
from typing import Annotated
from uuid import UUID

import jwt
from elasticsearch import AsyncElasticsearch
from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings, get_settings
from app.core.exceptions import AuthError, PermissionDeniedError
from app.core.security import decode_access_token
from app.db.elasticsearch import create_es_client
from app.db.postgres import create_engine, create_sessionmaker
from app.domain import Role, User
from app.repositories.medication_repo import EsMedicationRepository
from app.repositories.notification_repo import PgNotificationRepository
from app.repositories.protocols import (
    MedicationRepository,
    NotificationRepository,
    RefreshTokenRepository,
    TicketRepository,
    UserRepository,
)
from app.repositories.refresh_token_repo import PgRefreshTokenRepository
from app.repositories.ticket_repo import PgTicketRepository
from app.repositories.user_repo import PgUserRepository
from app.services.auth_service import AuthService
from app.services.medication_service import MedicationService, TaskDispatcher
from app.services.notification_service import NotificationService
from app.services.ticket_service import TicketService
from app.services.user_service import UserService
from app.tasks.dispatcher import CeleryTaskDispatcher

_bearer = HTTPBearer(auto_error=False)


@lru_cache
def _settings() -> Settings:
    return get_settings()


@lru_cache
def _sessionmaker() -> async_sessionmaker[AsyncSession]:
    return create_sessionmaker(create_engine(_settings()))


def get_settings_dep() -> Settings:
    return _settings()


async def get_session() -> AsyncIterator[AsyncSession]:
    async with _sessionmaker()() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise


async def get_es_client() -> AsyncIterator[AsyncElasticsearch]:
    client = create_es_client(_settings())
    try:
        yield client
    finally:
        await client.close()


SessionDep = Annotated[AsyncSession, Depends(get_session)]
EsDep = Annotated[AsyncElasticsearch, Depends(get_es_client)]
SettingsDep = Annotated[Settings, Depends(get_settings_dep)]


def get_user_repo(session: SessionDep) -> UserRepository:
    return PgUserRepository(session)


def get_refresh_repo(session: SessionDep) -> RefreshTokenRepository:
    return PgRefreshTokenRepository(session)


def get_ticket_repo(session: SessionDep) -> TicketRepository:
    return PgTicketRepository(session)


def get_notification_repo(session: SessionDep) -> NotificationRepository:
    return PgNotificationRepository(session)


def get_medication_repo(es: EsDep, settings: SettingsDep) -> MedicationRepository:
    return EsMedicationRepository(es, settings.medications_index)


def get_dispatcher() -> TaskDispatcher:
    return CeleryTaskDispatcher()


def get_auth_service(
    users: Annotated[UserRepository, Depends(get_user_repo)],
    refresh: Annotated[RefreshTokenRepository, Depends(get_refresh_repo)],
    settings: SettingsDep,
) -> AuthService:
    return AuthService(users, refresh, settings)


def get_user_service(
    users: Annotated[UserRepository, Depends(get_user_repo)],
) -> UserService:
    return UserService(users)


def get_medication_service(
    medications: Annotated[MedicationRepository, Depends(get_medication_repo)],
    tickets: Annotated[TicketRepository, Depends(get_ticket_repo)],
    dispatcher: Annotated[TaskDispatcher, Depends(get_dispatcher)],
) -> MedicationService:
    return MedicationService(medications, tickets, dispatcher)


def get_ticket_service(
    tickets: Annotated[TicketRepository, Depends(get_ticket_repo)],
    dispatcher: Annotated[TaskDispatcher, Depends(get_dispatcher)],
) -> TicketService:
    return TicketService(tickets, dispatcher)


def get_notification_service(
    notifications: Annotated[NotificationRepository, Depends(get_notification_repo)],
) -> NotificationService:
    return NotificationService(notifications)


async def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
    users: Annotated[UserRepository, Depends(get_user_repo)],
    settings: SettingsDep,
) -> User:
    """Resolve o usuário autenticado a partir do Bearer token.

    Raises:
        AuthError: Se o token estiver ausente, for inválido ou o usuário inativo.
    """
    if credentials is None:
        raise AuthError("credenciais ausentes")
    try:
        payload = decode_access_token(credentials.credentials, settings)
    except jwt.InvalidTokenError as exc:
        raise AuthError("token inválido") from exc
    user = await users.get_by_id(UUID(payload.sub))
    if user is None or not user.is_active:
        raise AuthError("usuário inválido")
    return user


def require_admin(
    current: Annotated[User, Depends(get_current_user)],
) -> User:
    """Garante que o usuário atual é admin.

    Raises:
        PermissionDeniedError: Se não for admin.
    """
    if current.role != Role.ADMIN:
        raise PermissionDeniedError("requer papel de administrador")
    return current
```

> Nota sobre `lru_cache`: cacheamos engine/sessionmaker (recursos custosos criados uma vez por processo), não estado de negócio. As sessões em si são criadas por request. Isto não é um singleton de domínio — é o composition root do processo web.

- [ ] **Step 4: Implementar `app/main.py`**

```python
"""App factory do FastAPI."""

from fastapi import FastAPI

from app.core.exceptions import register_exception_handlers


def create_app() -> FastAPI:
    """Cria e configura a aplicação FastAPI."""
    app = FastAPI(title="Gerenciamento de Medicamentos")
    register_exception_handlers(app)

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    # Routers registrados nas Tasks 17-19:
    from app.routers import auth, medications, notifications, tickets, users

    app.include_router(auth.router)
    app.include_router(users.router)
    app.include_router(medications.router)
    app.include_router(tickets.router)
    app.include_router(notifications.router)
    return app
```

> Ao chegar nesta task, os módulos de router ainda não existem. Para o teste de health passar agora, comente temporariamente o bloco de `include_router` (e o import) e descomente ao concluir as Tasks 17-19. Alternativamente, implemente esta task **após** os routers. **Recomendação:** implemente o `create_app` sem os routers primeiro (só `/health`), rode o teste, commit; depois adicione os routers nas tasks seguintes.

- [ ] **Step 5: Rodar (passa — versão só com /health)**

Run: `pytest tests/api/test_health.py -v && mypy app/core/dependencies.py`
Expected: PASS; mypy limpo.

- [ ] **Step 6: Commit**

```bash
git add app/core/dependencies.py app/main.py tests/api/test_health.py
git commit -m "feat: dependências DI e app factory com /health"
```

---

## Task 17: Router de autenticação

**Files:**
- Create: `app/routers/auth.py`
- Modify: `app/main.py` (incluir `auth.router`)
- Create: `tests/api/conftest.py`
- Test: `tests/api/test_auth_router.py`

**Interfaces:**
- Consumes: `AuthService` via `get_auth_service`, schemas de auth.
- Produces: `router = APIRouter(prefix="/auth", tags=["auth"])` com:
  - `POST /auth/register` → 201, `UserOut`
  - `POST /auth/login` → 200, `TokenResponse`
  - `POST /auth/refresh` → 200, `{"access_token": str, "token_type": "bearer"}`
  - `POST /auth/logout` → 204

- [ ] **Step 1: Criar `tests/api/conftest.py` (fixture de client com overrides)**

```python
# tests/api/conftest.py
import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.core.dependencies import (
    get_auth_service,
    get_medication_service,
    get_notification_service,
    get_ticket_service,
    get_user_repo,
    get_user_service,
)
from app.main import create_app
from app.services.auth_service import AuthService
from app.services.medication_service import MedicationService
from app.services.notification_service import NotificationService
from app.services.ticket_service import TicketService
from app.services.user_service import UserService
from tests.fakes import (
    FakeDispatcher,
    FakeMedicationRepository,
    FakeNotificationRepository,
    FakeRefreshTokenRepository,
    FakeTicketRepository,
    FakeUserRepository,
)


@pytest.fixture
def fake_settings() -> Settings:
    return Settings(
        database_url="postgresql+asyncpg://u:p@localhost/db",
        elasticsearch_url="http://localhost:9200",
        redis_url="redis://localhost:6379/0",
        jwt_secret="s" * 32,
        _env_file=None,
    )


@pytest.fixture
def context(fake_settings: Settings):
    users = FakeUserRepository()
    tickets = FakeTicketRepository()
    meds = FakeMedicationRepository()
    notes = FakeNotificationRepository()
    dispatcher = FakeDispatcher()
    refresh = FakeRefreshTokenRepository()
    return {
        "users": users,
        "tickets": tickets,
        "meds": meds,
        "notes": notes,
        "dispatcher": dispatcher,
        "refresh": refresh,
        "settings": fake_settings,
    }


@pytest.fixture
def client(context) -> TestClient:
    app = create_app()
    app.dependency_overrides[get_auth_service] = lambda: AuthService(
        context["users"], context["refresh"], context["settings"]
    )
    app.dependency_overrides[get_user_service] = lambda: UserService(context["users"])
    app.dependency_overrides[get_medication_service] = lambda: MedicationService(
        context["meds"], context["tickets"], context["dispatcher"]
    )
    app.dependency_overrides[get_ticket_service] = lambda: TicketService(
        context["tickets"], context["dispatcher"]
    )
    app.dependency_overrides[get_notification_service] = (
        lambda: NotificationService(context["notes"])
    )
    app.dependency_overrides[get_user_repo] = lambda: context["users"]
    return TestClient(app, raise_server_exceptions=True)
```

- [ ] **Step 2: Escrever os testes do router de auth**

```python
# tests/api/test_auth_router.py
from fastapi.testclient import TestClient


def test_register_returns_201_viewer(client: TestClient) -> None:
    response = client.post(
        "/auth/register", json={"email": "a@b.com", "password": "segredo123"}
    )

    assert response.status_code == 201
    assert response.json()["role"] == "VIEWER"


def test_login_returns_tokens(client: TestClient) -> None:
    client.post("/auth/register", json={"email": "a@b.com", "password": "segredo123"})

    response = client.post(
        "/auth/login", json={"email": "a@b.com", "password": "segredo123"}
    )

    assert response.status_code == 200
    body = response.json()
    assert body["access_token"] and body["refresh_token"]


def test_login_wrong_password_returns_401(client: TestClient) -> None:
    client.post("/auth/register", json={"email": "a@b.com", "password": "segredo123"})

    response = client.post(
        "/auth/login", json={"email": "a@b.com", "password": "errada9999"}
    )

    assert response.status_code == 401
```

- [ ] **Step 3: Rodar (falha)**

Run: `pytest tests/api/test_auth_router.py -v`
Expected: FAIL (rota inexistente → 404).

- [ ] **Step 4: Implementar `app/routers/auth.py`**

```python
"""Rotas de autenticação."""

from typing import Annotated

from fastapi import APIRouter, Depends, status

from app.core.dependencies import get_auth_service
from app.schemas.auth import (
    LoginRequest,
    RefreshRequest,
    RegisterRequest,
    TokenResponse,
)
from app.schemas.user import UserOut
from app.services.auth_service import AuthService

router = APIRouter(prefix="/auth", tags=["auth"])

AuthServiceDep = Annotated[AuthService, Depends(get_auth_service)]


@router.post("/register", status_code=status.HTTP_201_CREATED, response_model=UserOut)
async def register(body: RegisterRequest, service: AuthServiceDep) -> UserOut:
    user = await service.register(body.email, body.password)
    return UserOut.model_validate(user)


@router.post("/login", response_model=TokenResponse)
async def login(body: LoginRequest, service: AuthServiceDep) -> TokenResponse:
    pair = await service.login(body.email, body.password)
    return TokenResponse(
        access_token=pair.access_token, refresh_token=pair.refresh_token
    )


@router.post("/refresh")
async def refresh(body: RefreshRequest, service: AuthServiceDep) -> dict[str, str]:
    access = await service.refresh(body.refresh_token)
    return {"access_token": access, "token_type": "bearer"}


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(body: RefreshRequest, service: AuthServiceDep) -> None:
    await service.logout(body.refresh_token)
```

- [ ] **Step 5: Descomentar o registro dos routers em `app/main.py`**

Garanta que `app/main.py` (Task 16) inclua `app.include_router(auth.router)` ativo.

- [ ] **Step 6: Rodar (passa)**

Run: `pytest tests/api/test_auth_router.py -v && mypy app/routers/auth.py`
Expected: PASS; mypy limpo.

- [ ] **Step 7: Commit**

```bash
git add app/routers/auth.py app/main.py tests/api/conftest.py tests/api/test_auth_router.py
git commit -m "feat: router de autenticação"
```

---

## Task 18: Routers de medicamentos e usuários

**Files:**
- Create: `app/routers/medications.py`, `app/routers/users.py`
- Modify: `app/main.py` (incluir os routers)
- Test: `tests/api/test_medications_router.py`, `tests/api/test_users_router.py`

**Interfaces:**
- Consumes: `MedicationService`, `UserService`, `get_current_user`, `require_admin`, schemas.
- Produces:
  - `medications.router` (`prefix="/medications"`):
    - `GET /medications?query=&offset=&limit=` → `list[MedicationOut]` (autenticado)
    - `GET /medications/{id}` → `MedicationOut`
    - `POST /medications` → `WriteResponse` (201 se aplicado direto, 202 se virou chamado)
    - `PUT /medications/{id}` → `WriteResponse`
    - `DELETE /medications/{id}` → `WriteResponse` (200/202)
  - `users.router` (`prefix="/users"`, todas com `Depends(require_admin)`):
    - `GET /users` → `list[UserOut]`
    - `PATCH /users/{id}/role` → `UserOut`

Helper compartilhado para montar `WriteResponse` a partir de `WriteOutcome` (definir localmente em `medications.py`):
`_to_write_response(outcome: WriteOutcome) -> tuple[WriteResponse, int]` retornando o corpo e o status (`201`/`200` para aplicado, `202` para pendente).

- [ ] **Step 1: Escrever os testes (usando o `client` de conftest)**

```python
# tests/api/test_medications_router.py
from datetime import datetime, timezone

from fastapi.testclient import TestClient

from app.core.dependencies import get_current_user
from app.domain import Role, User
from app.main import create_app


def _login_headers(client: TestClient) -> dict[str, str]:
    client.post("/auth/register", json={"email": "v@b.com", "password": "segredo123"})
    token = client.post(
        "/auth/login", json={"email": "v@b.com", "password": "segredo123"}
    ).json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_viewer_create_returns_202_pending(client: TestClient, context) -> None:
    headers = _login_headers(client)

    response = client.post(
        "/medications",
        headers=headers,
        json={
            "nome": "Dipirona",
            "descricao": "analgésico",
            "laboratorio": "Lab X",
            "composicao": "dipirona",
        },
    )

    assert response.status_code == 202
    assert response.json()["status"] == "pending"
    assert response.json()["ticket_id"] is not None


def test_editor_create_returns_201_applied(context) -> None:
    # Sobrescreve o usuário atual para EDITOR e injeta os mesmos fakes
    from tests.api.conftest import *  # noqa: F401,F403 (reaproveita fixtures)

    editor = User(
        __import__("uuid").uuid4(), "e@b.com", "h", Role.EDITOR, True,
        datetime.now(timezone.utc),
    )
    app = create_app()
    # Overrides de serviço iguais aos de conftest.client seriam repetidos aqui;
    # para simplicidade, este teste assume o mesmo padrão de override e apenas
    # troca get_current_user:
    app.dependency_overrides[get_current_user] = lambda: editor
    # (demais overrides idênticos aos de conftest.client)
```

> **Simplificação para o implementador:** para os testes de EDITOR/ADMIN, estenda o `conftest.py` com uma factory fixture `client_as(role)` que cria o client com todos os overrides de serviço E sobrescreve `get_current_user` por um usuário do papel dado. Implemente-a assim antes de escrever os testes de EDITOR/ADMIN:

```python
# adicionar em tests/api/conftest.py
from datetime import datetime, timezone
from uuid import uuid4

from app.core.dependencies import get_current_user
from app.domain import Role, User


@pytest.fixture
def client_as(context):
    def _make(role: Role) -> TestClient:
        app = create_app()
        app.dependency_overrides[get_auth_service] = lambda: AuthService(
            context["users"], context["refresh"], context["settings"]
        )
        app.dependency_overrides[get_user_service] = lambda: UserService(
            context["users"]
        )
        app.dependency_overrides[get_medication_service] = lambda: MedicationService(
            context["meds"], context["tickets"], context["dispatcher"]
        )
        app.dependency_overrides[get_ticket_service] = lambda: TicketService(
            context["tickets"], context["dispatcher"]
        )
        app.dependency_overrides[get_notification_service] = (
            lambda: NotificationService(context["notes"])
        )
        user = User(
            uuid4(), f"{role.value.lower()}@b.com", "h", role, True,
            datetime.now(timezone.utc),
        )
        app.dependency_overrides[get_current_user] = lambda: user
        return TestClient(app)

    return _make
```

Então o teste de EDITOR fica:

```python
# tests/api/test_medications_router.py (continuação)
from app.domain import Role


def test_editor_create_applies_directly(client_as) -> None:
    client = client_as(Role.EDITOR)

    response = client.post(
        "/medications",
        json={
            "nome": "Dipirona",
            "descricao": "analgésico",
            "laboratorio": "Lab X",
            "composicao": "dipirona",
        },
    )

    assert response.status_code == 201
    assert response.json()["status"] == "applied"
    assert response.json()["medication"]["nome"] == "Dipirona"
```

```python
# tests/api/test_users_router.py
from app.domain import Role


def test_list_users_requires_admin(client_as) -> None:
    viewer_client = client_as(Role.VIEWER)

    assert viewer_client.get("/users").status_code == 403


def test_admin_lists_users(client_as, context) -> None:
    import asyncio

    asyncio.get_event_loop().run_until_complete(
        context["users"].create("x@b.com", "h", Role.VIEWER)
    )
    admin_client = client_as(Role.ADMIN)

    response = admin_client.get("/users")

    assert response.status_code == 200
    assert isinstance(response.json(), list)
```

- [ ] **Step 2: Rodar (falha)**

Run: `pytest tests/api/test_medications_router.py tests/api/test_users_router.py -v`
Expected: FAIL (rotas inexistentes).

- [ ] **Step 3: Implementar `app/routers/medications.py`**

```python
"""Rotas de medicamentos."""

from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response, status

from app.core.dependencies import get_current_user, get_medication_service
from app.domain import MedicationData, User
from app.schemas.medication import MedicationIn, MedicationOut, WriteResponse
from app.services.medication_service import MedicationService, WriteOutcome

router = APIRouter(prefix="/medications", tags=["medications"])

ServiceDep = Annotated[MedicationService, Depends(get_medication_service)]
CurrentUser = Annotated[User, Depends(get_current_user)]


def _write_response(outcome: WriteOutcome, response: Response) -> WriteResponse:
    if outcome.ticket_id is not None:
        response.status_code = status.HTTP_202_ACCEPTED
        return WriteResponse(status="pending", ticket_id=outcome.ticket_id)
    medication = (
        MedicationOut.model_validate(outcome.applied) if outcome.applied else None
    )
    return WriteResponse(status="applied", medication=medication)


@router.get("", response_model=list[MedicationOut])
async def list_medications(
    service: ServiceDep,
    _: CurrentUser,
    query: Annotated[str | None, Query()] = None,
    offset: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
) -> list[MedicationOut]:
    meds = await service.search(query, offset, limit)
    return [MedicationOut.model_validate(m) for m in meds]


@router.get("/{medication_id}", response_model=MedicationOut)
async def get_medication(
    medication_id: str, service: ServiceDep, _: CurrentUser
) -> MedicationOut:
    med = await service.get(medication_id)
    return MedicationOut.model_validate(med)


@router.post("", status_code=status.HTTP_201_CREATED, response_model=WriteResponse)
async def create_medication(
    body: MedicationIn, service: ServiceDep, actor: CurrentUser, response: Response
) -> WriteResponse:
    outcome = await service.create(MedicationData(**body.model_dump()), actor)
    return _write_response(outcome, response)


@router.put("/{medication_id}", response_model=WriteResponse)
async def update_medication(
    medication_id: str,
    body: MedicationIn,
    service: ServiceDep,
    actor: CurrentUser,
    response: Response,
) -> WriteResponse:
    outcome = await service.update(
        medication_id, MedicationData(**body.model_dump()), actor
    )
    return _write_response(outcome, response)


@router.delete("/{medication_id}", response_model=WriteResponse)
async def delete_medication(
    medication_id: str, service: ServiceDep, actor: CurrentUser, response: Response
) -> WriteResponse:
    outcome = await service.delete(medication_id, actor)
    return _write_response(outcome, response)
```

- [ ] **Step 4: Implementar `app/routers/users.py`**

```python
"""Rotas de gestão de usuários (admin)."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends

from app.core.dependencies import get_user_service, require_admin
from app.domain import User
from app.schemas.user import RoleUpdate, UserOut
from app.services.user_service import UserService

router = APIRouter(prefix="/users", tags=["users"])

ServiceDep = Annotated[UserService, Depends(get_user_service)]


@router.get("", response_model=list[UserOut])
async def list_users(
    service: ServiceDep, _: Annotated[User, Depends(require_admin)]
) -> list[UserOut]:
    users = await service.list_all()
    return [UserOut.model_validate(u) for u in users]


@router.patch("/{user_id}/role", response_model=UserOut)
async def update_role(
    user_id: UUID,
    body: RoleUpdate,
    service: ServiceDep,
    _: Annotated[User, Depends(require_admin)],
) -> UserOut:
    user = await service.set_role(user_id, body.role)
    return UserOut.model_validate(user)
```

- [ ] **Step 5: Rodar (passa)**

Run: `pytest tests/api/test_medications_router.py tests/api/test_users_router.py -v && mypy app/routers/medications.py app/routers/users.py`
Expected: PASS; mypy limpo.

- [ ] **Step 6: Commit**

```bash
git add app/routers/medications.py app/routers/users.py app/main.py tests/api/conftest.py tests/api/test_medications_router.py tests/api/test_users_router.py
git commit -m "feat: routers de medicamentos e usuários"
```

---

## Task 19: Routers de chamados e notificações

**Files:**
- Create: `app/routers/tickets.py`, `app/routers/notifications.py`
- Modify: `app/main.py`
- Test: `tests/api/test_tickets_router.py`, `tests/api/test_notifications_router.py`

**Interfaces:**
- Consumes: `TicketService`, `NotificationService`, `get_current_user`, `require_admin`, schemas.
- Produces:
  - `tickets.router` (`prefix="/tickets"`):
    - `GET /tickets` → `list[TicketOut]` (autenticado; escopo pelo service)
    - `GET /tickets/{id}` → `TicketOut`
    - `POST /tickets/{id}/approve` → `TicketOut` (admin)
    - `POST /tickets/{id}/reject` → `TicketOut` (admin, body `RejectRequest`)
  - `notifications.router` (`prefix="/notifications"`, admin):
    - `GET /notifications` → `list[NotificationOut]`
    - `PATCH /notifications/{id}/read` → `NotificationOut`

- [ ] **Step 1: Escrever os testes**

```python
# tests/api/test_tickets_router.py
from app.domain import Role


def test_viewer_creates_then_lists_own_ticket(client_as, context) -> None:
    viewer_client = client_as(Role.VIEWER)
    viewer_client.post(
        "/medications",
        json={
            "nome": "Dipirona",
            "descricao": "d",
            "laboratorio": "l",
            "composicao": "c",
        },
    )

    response = viewer_client.get("/tickets")

    assert response.status_code == 200
    assert len(response.json()) == 1


def test_admin_approves_ticket(client_as, context) -> None:
    viewer_client = client_as(Role.VIEWER)
    ticket_id = viewer_client.post(
        "/medications",
        json={
            "nome": "Dipirona",
            "descricao": "d",
            "laboratorio": "l",
            "composicao": "c",
        },
    ).json()["ticket_id"]
    admin_client = client_as(Role.ADMIN)

    response = admin_client.post(f"/tickets/{ticket_id}/approve")

    assert response.status_code == 200
    assert response.json()["status"] == "APPROVED"
    assert ticket_id in [str(t) for t in context["dispatcher"].applied]


def test_reject_requires_reason(client_as, context) -> None:
    viewer_client = client_as(Role.VIEWER)
    ticket_id = viewer_client.post(
        "/medications",
        json={
            "nome": "Dipirona",
            "descricao": "d",
            "laboratorio": "l",
            "composicao": "c",
        },
    ).json()["ticket_id"]
    admin_client = client_as(Role.ADMIN)

    response = admin_client.post(
        f"/tickets/{ticket_id}/reject", json={"reason": "dados incorretos"}
    )

    assert response.status_code == 200
    assert response.json()["status"] == "REJECTED"
```

```python
# tests/api/test_notifications_router.py
from app.domain import Role


def test_notifications_endpoint_requires_admin(client_as) -> None:
    viewer_client = client_as(Role.VIEWER)

    assert viewer_client.get("/notifications").status_code == 403


def test_admin_lists_notifications_empty(client_as) -> None:
    admin_client = client_as(Role.ADMIN)

    response = admin_client.get("/notifications")

    assert response.status_code == 200
    assert response.json() == []
```

- [ ] **Step 2: Rodar (falha)**

Run: `pytest tests/api/test_tickets_router.py tests/api/test_notifications_router.py -v`
Expected: FAIL (rotas inexistentes).

- [ ] **Step 3: Implementar `app/routers/tickets.py`**

```python
"""Rotas de chamados de aprovação."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends

from app.core.dependencies import (
    get_current_user,
    get_ticket_service,
    require_admin,
)
from app.domain import User
from app.schemas.ticket import RejectRequest, TicketOut
from app.services.ticket_service import TicketService

router = APIRouter(prefix="/tickets", tags=["tickets"])

ServiceDep = Annotated[TicketService, Depends(get_ticket_service)]
CurrentUser = Annotated[User, Depends(get_current_user)]
AdminUser = Annotated[User, Depends(require_admin)]


@router.get("", response_model=list[TicketOut])
async def list_tickets(service: ServiceDep, actor: CurrentUser) -> list[TicketOut]:
    tickets = await service.list_for(actor)
    return [TicketOut.model_validate(t) for t in tickets]


@router.get("/{ticket_id}", response_model=TicketOut)
async def get_ticket(
    ticket_id: UUID, service: ServiceDep, actor: CurrentUser
) -> TicketOut:
    ticket = await service.get_for(ticket_id, actor)
    return TicketOut.model_validate(ticket)


@router.post("/{ticket_id}/approve", response_model=TicketOut)
async def approve_ticket(
    ticket_id: UUID, service: ServiceDep, admin: AdminUser
) -> TicketOut:
    ticket = await service.approve(ticket_id, admin)
    return TicketOut.model_validate(ticket)


@router.post("/{ticket_id}/reject", response_model=TicketOut)
async def reject_ticket(
    ticket_id: UUID, body: RejectRequest, service: ServiceDep, admin: AdminUser
) -> TicketOut:
    ticket = await service.reject(ticket_id, admin, body.reason)
    return TicketOut.model_validate(ticket)
```

- [ ] **Step 4: Implementar `app/routers/notifications.py`**

```python
"""Rotas de notificações (admin)."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends

from app.core.dependencies import get_notification_service, require_admin
from app.domain import User
from app.schemas.notification import NotificationOut
from app.services.notification_service import NotificationService

router = APIRouter(prefix="/notifications", tags=["notifications"])

ServiceDep = Annotated[NotificationService, Depends(get_notification_service)]
AdminUser = Annotated[User, Depends(require_admin)]


@router.get("", response_model=list[NotificationOut])
async def list_notifications(
    service: ServiceDep, admin: AdminUser
) -> list[NotificationOut]:
    notes = await service.list_for(admin.id)
    return [NotificationOut.model_validate(n) for n in notes]


@router.patch("/{notification_id}/read", response_model=NotificationOut)
async def mark_read(
    notification_id: UUID, service: ServiceDep, admin: AdminUser
) -> NotificationOut:
    note = await service.mark_read(notification_id, admin.id)
    return NotificationOut.model_validate(note)
```

- [ ] **Step 5: Rodar (passa)**

Run: `pytest tests/api -v && mypy app/routers`
Expected: PASS; mypy limpo.

- [ ] **Step 6: Commit**

```bash
git add app/routers/tickets.py app/routers/notifications.py app/main.py tests/api/test_tickets_router.py tests/api/test_notifications_router.py
git commit -m "feat: routers de chamados e notificações"
```

---

## Task 20: Bootstrap do admin, startup do índice ES e README

**Files:**
- Create: `app/cli.py`
- Modify: `app/main.py` (lifespan que garante o índice ES no startup)
- Create: `README.md`
- Test: `tests/unit/test_cli.py`

**Interfaces:**
- Consumes: `Settings`, `AuthService`/`PgUserRepository`, `ensure_index`.
- Produces:
  - `async def bootstrap_admin(users: UserRepository, email: str, password: str) -> None` — cria um usuário `ADMIN` se ainda não existir (idempotente).
  - `main() -> None` em `app/cli.py` — entrypoint que lê `bootstrap_admin_email`/`bootstrap_admin_password` das Settings e cria o admin (comando `python -m app.cli`).
  - `lifespan` no `create_app` que chama `ensure_index` no startup.

- [ ] **Step 1: Escrever o teste de bootstrap**

```python
# tests/unit/test_cli.py
from app.cli import bootstrap_admin
from app.domain import Role
from tests.fakes import FakeUserRepository


async def test_bootstrap_creates_admin_once() -> None:
    repo = FakeUserRepository()

    await bootstrap_admin(repo, "admin@b.com", "segredo123")
    await bootstrap_admin(repo, "admin@b.com", "segredo123")

    admins = [u for u in await repo.list_all() if u.role == Role.ADMIN]
    assert len(admins) == 1
    assert admins[0].email == "admin@b.com"
```

- [ ] **Step 2: Rodar (falha)**

Run: `pytest tests/unit/test_cli.py -v`
Expected: FAIL com `ModuleNotFoundError`.

- [ ] **Step 3: Implementar `app/cli.py`**

```python
"""Entrypoint de bootstrap (criação do admin inicial)."""

import asyncio

from app.core.config import get_settings
from app.core.security import hash_password
from app.db.postgres import create_engine, create_sessionmaker
from app.domain import Role
from app.repositories.protocols import UserRepository
from app.repositories.user_repo import PgUserRepository


async def bootstrap_admin(
    users: UserRepository, email: str, password: str
) -> None:
    """Cria um admin se ainda não existir (idempotente)."""
    if await users.get_by_email(email) is not None:
        return
    await users.create(email, hash_password(password), Role.ADMIN)


async def _run() -> None:
    settings = get_settings()
    if not settings.bootstrap_admin_email or not settings.bootstrap_admin_password:
        raise SystemExit("Defina BOOTSTRAP_ADMIN_EMAIL e BOOTSTRAP_ADMIN_PASSWORD")
    maker = create_sessionmaker(create_engine(settings))
    async with maker() as session:
        await bootstrap_admin(
            PgUserRepository(session),
            settings.bootstrap_admin_email,
            settings.bootstrap_admin_password,
        )
        await session.commit()


def main() -> None:
    asyncio.run(_run())


if __name__ == "__main__":
    main()
```

- [ ] **Step 4: Adicionar `lifespan` ao `create_app` (startup do índice)**

Em `app/main.py`, adicione:

```python
from contextlib import asynccontextmanager
from collections.abc import AsyncIterator

from app.core.config import get_settings
from app.db.elasticsearch import create_es_client, ensure_index


@asynccontextmanager
async def _lifespan(_: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    client = create_es_client(settings)
    try:
        await ensure_index(client, settings.medications_index)
    finally:
        await client.close()
    yield


# e passe lifespan=_lifespan em FastAPI(...):
#   app = FastAPI(title="Gerenciamento de Medicamentos", lifespan=_lifespan)
```

> O teste `tests/api/test_health.py` usa `TestClient` como context manager implícito; o `lifespan` tentará conectar ao ES. Para testes de API que não têm ES, o `create_app` continua utilizável, mas o `TestClient` dispara o lifespan ao entrar no `with`. Ajuste: instancie `TestClient(create_app())` **sem** `with` nos testes (o FastAPI TestClient só executa lifespan quando usado como context manager). Os testes deste plano usam `TestClient(app)` diretamente, portanto o lifespan não roda — mantendo os testes de API isolados do ES.

- [ ] **Step 5: Escrever o `README.md`**

```markdown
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
```

- [ ] **Step 6: Criar `.env.example`**

```
DATABASE_URL=postgresql+asyncpg://meds:meds@localhost:5432/meds
ELASTICSEARCH_URL=http://localhost:9200
REDIS_URL=redis://localhost:6379/0
JWT_SECRET=change-me-to-a-32-plus-char-secret-value
BOOTSTRAP_ADMIN_EMAIL=admin@example.com
BOOTSTRAP_ADMIN_PASSWORD=change-me
```

- [ ] **Step 7: Rodar tudo (unit/api)**

Run: `pytest -m "not integration" -v && ruff check . && mypy app`
Expected: PASS; ruff/mypy limpos.

- [ ] **Step 8: Commit**

```bash
git add app/cli.py app/main.py README.md .env.example tests/unit/test_cli.py
git commit -m "feat: bootstrap do admin, startup do índice ES e README"
```

---

## Self-Review (feita pelo autor do plano)

**Cobertura da spec:**
- CRUD de medicamentos → Tasks 10, 14, 18. ✅
- Campos nome/descricao/laboratorio/composicao → Tasks 2, 7, 14. ✅
- JWT + refresh token → Tasks 4, 8, 17. ✅
- Roles ADMIN/EDITOR/VIEWER + promoção → Tasks 2, 9, 10, 18. ✅
- VIEWER gera chamado (create/edit/delete) → Task 10. ✅
- Chamados no Postgres → Tasks 12, 13. ✅
- Aprovar/rejeitar chamado → Task 11, 19. ✅
- Celery notifica admin + aplica mudança → Task 15. ✅
- Notificações no banco + endpoint → Tasks 9, 13, 19. ✅
- Medicamentos no Elasticsearch → Task 14. ✅
- Exceções de domínio + handlers → Task 5. ✅
- Testes (unit/api/integration, fakes, mock só na borda) → todas as tasks. ✅
- Tooling (uv/ruff/mypy/pytest) → Task 1. ✅
- Bootstrap do admin (decisão em aberto da spec) → Task 20. ✅
- Índice ES no startup (decisão em aberto) → Task 20. ✅
- Estratégia de índice de teste (decisão em aberto) → Task 14 usa índice dedicado `medications_test`. ✅

**Consistência de tipos:** `TaskDispatcher` definido na Task 10 e reutilizado nas Tasks 11/15/16. `WriteOutcome` (service) → `WriteResponse` (schema) mapeados na Task 18. Protocols da Task 6 batem com implementações das Tasks 13/14 e com os fakes da Task 7. `Role`/`TicketStatus`/`TicketAction` consistentes desde a Task 2.

**Notas de risco conhecidas (para o executor):**
- Task 16/20: ordem entre `create_app` (routers) e existência dos routers — seguir a recomendação de implementar `/health` primeiro e ativar `include_router` ao longo das Tasks 17-19.
- Task 15: `notify_admins_task` e `apply_ticket_task` chamam `get_settings()` no worker; isso é composition root do processo Celery, aceitável.
- Tarefas `integration` exigem `docker-compose up` e `alembic upgrade head`; rode-as localmente antes do merge.

