# Design — API de Gerenciamento de Medicamentos

**Data:** 2026-07-22
**Status:** Aprovado (design), pendente de plano de implementação

## Visão geral

API **somente backend** para gerenciar informações sobre medicamentos (nome,
descrição, laboratório, composição). Operações de escrita são controladas por
autenticação e autorização baseada em papéis (roles). Usuários sem permissão de
escrita direta geram **chamados de aprovação** que o admin revisa; a notificação
ao admin e a aplicação da mudança aprovada são processadas em background com
Celery.

Projeto de estudo — o objetivo inclui exercitar FastAPI, dois backends de
persistência (Postgres e Elasticsearch) e Celery, seguindo as skills locais de
`coding-standards`, `testing` e `tooling`.

## Requisitos

### Funcionais
- CRUD de medicamentos: criar, editar, deletar, visualizar.
- Campos do medicamento: `nome`, `descricao`, `laboratorio`, `composicao`.
- Autenticação com JWT (access + refresh token).
- Autorização por papéis: `ADMIN`, `EDITOR`, `VIEWER`.
  - `VIEWER` (padrão no registro): apenas leitura; toda escrita gera chamado.
  - `EDITOR`: escreve direto, sem chamado.
  - `ADMIN`: escreve direto, aprova/rejeita chamados e promove/rebaixa usuários.
- "Promover" = admin altera a role de um usuário `VIEWER` → `EDITOR`.
- Fluxo de chamados para escrita de `VIEWER` (create/edit/delete):
  - abertura de chamado grava registro `PENDING` e notifica o admin;
  - admin aprova (aplica a mudança) ou rejeita (com motivo).
- Notificações ao admin gravadas no banco, consultáveis via endpoint.

### Não funcionais / restrições
- Backend em Python + FastAPI.
- Medicamentos persistidos em Elasticsearch.
- Usuários, refresh tokens, chamados e notificações persistidos em Postgres.
- Celery (broker Redis) para notificação e aplicação assíncrona.
- Aderência às skills locais: `uv`, `ruff`, `mypy --strict`, `pytest`, `pyscn`;
  Pydantic nas fronteiras; injeção de dependência; `Protocol` para interfaces;
  type hints e docstrings Google em APIs públicas; sem exceções silenciosas.

### Fora de escopo (YAGNI por enquanto)
- Frontend / UI.
- RBAC genérico configurável (mantemos 3 papéis fixos).
- Envio de e-mail real (notificação é registro no banco).
- OAuth/OIDC externo.

## Arquitetura

Organização **por camadas/tipo técnico**. Mesmo neste layout, os repositórios
ficam atrás de `Protocol` e são injetados via dependências do FastAPI, mantendo
os services desacoplados da tecnologia de persistência (Postgres vs Elasticsearch).

### Stack
- **API:** FastAPI + Uvicorn.
- **Postgres:** SQLAlchemy 2.0 (async, asyncpg) + Alembic (migrações).
- **Elasticsearch:** `elasticsearch-py` (cliente async na API; cliente síncrono no worker).
- **Assíncrono:** Celery + Redis (broker/result backend).
- **Validação/config:** Pydantic v2 + pydantic-settings.
- **Segurança:** PyJWT (JWT), passlib/bcrypt (hash de senha).
- **Qualidade:** uv, ruff, mypy (strict), pytest (+pytest-cov), pyscn.

### Estrutura de pastas
```
gerenciamento-medicacoes/
  pyproject.toml
  docker-compose.yml          # postgres, elasticsearch, redis, api, worker
  alembic/                    # migrações do Postgres
  app/
    main.py                   # cria FastAPI, registra routers e exception handlers
    core/
      config.py               # Settings (pydantic-settings)
      security.py             # hash/verify senha, encode/decode JWT
      dependencies.py         # get_current_user, require_role, get_*_repo (DI)
      exceptions.py           # exceções de domínio
    db/
      postgres.py             # engine/sessionmaker async
      elasticsearch.py        # cliente ES async + bootstrap de índice
    models/                   # ORM SQLAlchemy: user, refresh_token, ticket, notification
    schemas/                  # Pydantic por domínio (request/response)
    repositories/             # Protocol + implementações (PG e ES)
    services/                 # regra de negócio (auth, medication, ticket, notification, user)
    routers/                  # auth, users, medications, tickets, notifications
    tasks/
      celery_app.py           # instância Celery
      ticket_tasks.py         # notify_admins_task / apply_ticket_task
  tests/
    conftest.py
    unit/                     # services com repositórios fake
    api/                      # TestClient com dependências sobrescritas
```

## Modelo de dados

### Postgres (SQLAlchemy)
- **User**: `id` (UUID), `email` (único), `hashed_password`, `role`
  (`ADMIN`/`EDITOR`/`VIEWER`), `is_active` (bool), `created_at`.
- **RefreshToken**: `id`, `user_id` (FK User), `token_hash`, `expires_at`,
  `revoked` (bool), `created_at`.
- **Ticket**: `id`, `action` (`CREATE`/`UPDATE`/`DELETE`),
  `medication_id` (nulo em `CREATE`), `payload` (JSONB com dados propostos),
  `status` (`PENDING`/`APPROVED`/`REJECTED`/`APPLIED`/`FAILED`),
  `requested_by` (FK User), `reviewed_by` (FK User, nulo até revisão),
  `review_reason` (nulo), `created_at`, `reviewed_at` (nulo).
- **Notification**: `id`, `recipient_id` (FK User, admin), `ticket_id` (FK Ticket),
  `message`, `is_read` (bool), `created_at`.

### Elasticsearch (índice `medications`)
- Documento: `id`, `nome`, `descricao`, `laboratorio`, `composicao`,
  `created_at`, `updated_at`.
- Mapping: `nome` e `laboratorio` como `text` com subcampo `keyword`
  (busca textual + ordenação/filtro exato); `descricao` e `composicao` como `text`.

## Endpoints

### Auth
- `POST /auth/register` — cria usuário `VIEWER`.
- `POST /auth/login` — retorna access token + refresh token.
- `POST /auth/refresh` — novo access token a partir do refresh válido.
- `POST /auth/logout` — revoga o refresh token.

### Users (admin)
- `GET /users` — lista usuários.
- `PATCH /users/{id}/role` — promove/rebaixa (`VIEWER` ⇄ `EDITOR`).

### Medications
- `GET /medications` — busca com paginação (autenticado).
- `GET /medications/{id}` — detalhe (autenticado).
- `POST /medications` — criar (comportamento depende da role).
- `PUT /medications/{id}` — editar (comportamento depende da role).
- `DELETE /medications/{id}` — deletar (comportamento depende da role).

### Tickets
- `GET /tickets` — admin vê todos; usuário comum vê apenas os seus.
- `GET /tickets/{id}` — detalhe (autor ou admin).
- `POST /tickets/{id}/approve` — admin aprova (aplica mudança).
- `POST /tickets/{id}/reject` — admin rejeita (exige motivo).

### Notifications (admin)
- `GET /notifications` — lista notificações do admin atual.
- `PATCH /notifications/{id}/read` — marca como lida.

## Autenticação e autorização

- **Login** retorna access token curto (~15 min, claims `sub` e `role`) e refresh
  token longo. O hash do refresh é guardado em Postgres e pode ser revogado.
- `POST /auth/refresh` emite novo access; `POST /auth/logout` marca o refresh como
  `revoked`.
- Dependências FastAPI: `get_current_user` (decodifica JWT, valida usuário ativo)
  e `require_role(...)` para rotas restritas a admin.

### Lógica de escrita em medicamentos (POST/PUT/DELETE)
- `ADMIN` ou `EDITOR` → executa a operação direto no Elasticsearch; resposta
  `201` (create) ou `200` (update/delete).
- `VIEWER` → cria `Ticket` `PENDING` com o payload proposto, enfileira
  `notify_admins_task`; resposta `202 Accepted` com o `id` do chamado.

## Fluxo de chamados + Celery

1. `VIEWER` solicita escrita → service cria `Ticket(PENDING)` com o `payload`
   proposto e enfileira **`notify_admins_task`**.
2. `notify_admins_task` grava uma `Notification` para cada admin.
3. Admin consulta `/tickets` e `/notifications` e então aprova ou rejeita.
4. **Approve** → ticket vira `APPROVED` e enfileira **`apply_ticket_task`**, que
   executa a operação no Elasticsearch (create/update/delete) e marca o ticket
   como `APPLIED`. Se falhar (ex.: medicamento já não existe), o erro é logado
   (sem engolir exceção) e o ticket fica `FAILED`.
5. **Reject** → ticket vira `REJECTED` com `review_reason`; nada é aplicado.

**Nota técnica:** as tasks Celery rodam no worker de forma síncrona, usando
clientes síncronos de Postgres e Elasticsearch, evitando misturar event loops
com o código async da API.

## Tratamento de erros

- Exceções de domínio próprias: `NotFoundError`, `PermissionDeniedError`,
  `ConflictError`, `AuthError`.
- Exception handlers do FastAPI mapeiam cada exceção para JSON consistente
  (`{"detail": ...}`) e status HTTP correto: `401` (não autenticado), `403`
  (sem permissão), `404` (não encontrado), `409` (conflito), `422` (validação).
- Nenhuma exceção é silenciada; falhas em background refletem no status do ticket
  e são logadas.

## Estratégia de testes

- **Unit (services):** repositórios **fake** implementando os `Protocol`, sem
  tocar Postgres/Elasticsearch. Regras de decisão (`VIEWER` gera chamado,
  `EDITOR`/`ADMIN` escreve direto) cobertas com `parametrize`.
- **API:** `TestClient` com `app.dependency_overrides` substituindo repositórios
  e segurança.
- **Celery:** tasks testadas invocando a função diretamente, com dependências
  externas mockadas na borda (`autospec`).
- Mock somente nas bordas externas (cliente ES, broker); lógica interna nunca é
  mockada. Estrutura AAA, um comportamento por teste, nomes descritivos.

## Decisões em aberto para o plano de implementação
- Bootstrap do primeiro admin (seed via variável de ambiente / comando CLI).
- Política de índice ES em ambiente de teste (índice dedicado vs mock do cliente).
- Estratégia de migração inicial do Alembic e criação do índice ES no startup.
