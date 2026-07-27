# Code Review — PR #1

**Alvo:** https://github.com/DavidJuliao/gerenciamento-medicacoes/pull/1/changes
**Nível:** high (revisão exaustiva com múltiplos ângulos + verificação independente)
**Data:** 2026-07-24
**Escopo:** 89 arquivos alterados (`git diff origin/main...HEAD`)

## Resumo

O tema central são **bugs de consistência transacional**: tasks Celery
(`notify_admins`, `apply_ticket`) são enfileiradas enquanto a linha do ticket
ainda está apenas em `flush()` (não commitada), então o worker corre contra o
commit da requisição — podendo perder notificações ou mutar o Elasticsearch por
uma aprovação que depois sofre rollback. Os demais achados de correção envolvem
500s não tratados (claim de JWT ausente, paginação profunda) e uma divergência
entre os repositórios sync/async. O restante são pontos de manutenibilidade:
cliente ES construído por requisição, `mark_read` ineficiente e duplicação
generalizada do schema do documento de medicamento e da lógica de roteamento de
escrita.

**10 achados** sobreviveram à verificação independente (1 candidato foi refutado).

---

## Correctness

### 1. `notify_admins` enfileirado antes do commit do ticket
**Arquivo:** `app/services/medication_service.py:99` · **CONFIRMED**

A task Celery `notify_admins` é enfileirada (`dispatcher.delay`) ainda dentro da
transação do DB da requisição, antes de `get_session` commitar o INSERT do ticket.

**Cenário de falha:** Um VIEWER cria/atualiza/deleta um medicamento. `_open_ticket`
faz `flush` do ticket e imediatamente enfileira `notify_admins_task` via Redis, mas
a transação de `get_session` só commita depois que o handler retorna. O worker
frequentemente consome a task antes do commit — então `SyncTicketStore.get_ticket`
retorna `None`, `_notify_admins` loga `'chamado nao encontrado ao notificar'` e
retorna: os admins nunca recebem a notificação. Se o commit depois falhar/rollback,
a notificação é definitivamente perdida.

### 2. CREATE aprovado indexa medicamento sob `ticket_id` sem write-back
**Arquivo:** `app/tasks/ticket_tasks.py:68` · **CONFIRMED**

Ao aplicar um ticket CREATE de VIEWER, o medicamento é indexado com
`doc_id=ticket_id` e nunca é gravado de volta em `ticket.medication_id`, então o
medicamento criado não pode ser correlacionado nem buscado por id.

**Cenário de falha:** Um VIEWER cria um medicamento; o ticket é armazenado com
`medication_id=None`. Na aprovação, `_apply_ticket` calcula
`doc_id = str(ticket["medication_id"] or ticket_id)` (linha 68) e indexa o novo
medicamento no Elasticsearch usando o UUID do ticket como id do documento, mas
nunca atualiza a coluna `medication_id` do ticket. Depois disso, `GET /tickets/{id}`
retorna `medication_id=null` e o solicitante não tem id para chamar
`GET /medications/{id}`; a única forma de achar o medicamento criado é busca
full-text, e não há vínculo persistido entre o ticket e o medicamento resultante.

### 3. `apply_ticket` enfileirado antes do commit de APPROVED
**Arquivo:** `app/services/ticket_service.py:50` · **PLAUSIBLE**

A task `apply_ticket` é enfileirada antes do commit do status APPROVED, e o worker
nunca verifica o status — então uma aprovação com rollback ainda muta o Elasticsearch.

**Cenário de falha:** Um admin chama `POST /tickets/{id}/approve`. `approve` seta
status APPROVED (só `flush`) e depois `enqueue_apply_ticket(updated.id)` dispara a
mensagem Celery antes de `get_session` commitar (dependencies.py:60). `_apply_ticket`
lê o ticket e aplica o CREATE/UPDATE/DELETE ao Elasticsearch, commitando
`status=APPLIED` em sua própria sessão, SEM nunca checar que o ticket está APPROVED.
Se o commit da requisição da API então falhar ou sofrer rollback, o Postgres nunca
persiste a aprovação — mas o medicamento já foi criado/atualizado/deletado no
Elasticsearch, deixando o estado do ticket e o Elasticsearch permanentemente
divergentes.

> **Nota:** o verificador levantou que o lock de linha do Postgres (mantido pelo
> `flush` do UPDATE até o commit da requisição) pode impedir a corrida exatamente na
> direção descrita. Vale confirmar o comportamento antes de dimensionar a correção,
> mas a ausência de revalidação de status no worker é um risco real.

### 4. JWT sem claim `role`/`sub` gera 500 em vez de 401
**Arquivo:** `app/core/dependencies.py:151` · **CONFIRMED**

`get_current_user` só captura `jwt.InvalidTokenError`, mas `decode_access_token`
acessa `data['sub']`/`data['role']`, que lança `KeyError` num token validamente
assinado porém sem essas claims.

**Cenário de falha:** Um JWT assinado com o secret configurado mas sem a claim
`'role'` (ou `'sub'`) — ex.: token emitido por outro componente que compartilha o
secret, ou um formato legado/futuro — passa em `jwt.decode`, então
`decode_access_token` lança `KeyError` ao acessar `data['role']`. Como `KeyError`
não é `jwt.InvalidTokenError`, ele escapa do bloco `except` e vira um HTTP 500 não
tratado em vez de um 401 Unauthorized.

### 5. `search()` sem limite superior de `offset` excede `max_result_window`
**Arquivo:** `app/repositories/medication_repo.py:34` · **CONFIRMED**

`search()` passa `from_=offset` sem limite superior no offset (o `Query` só impõe
`ge=0`), então paginação profunda ultrapassa o `max_result_window` padrão do
Elasticsearch (10000).

**Cenário de falha:** Um cliente chama `GET /medications?offset=10000&limit=20`.
`from_+size` excede `index.max_result_window=10000`; o Elasticsearch lança
`query_phase_execution_exception`, que não é tratado, retornando um HTTP 500 não
tratado em vez de uma página vazia ou um 400.

---

## Cleanup / Manutenibilidade

### 6. `update` sync recria documento ausente; diverge do repo async
**Arquivo:** `app/tasks/worker_data.py:63` · **CONFIRMED**

`SyncMedicationRepository.update` silenciosamente cria um documento quando ele não
existe, diferente de `EsMedicationRepository.update`, que lança `KeyError`.

**Cenário de falha:** O update async da API lança `KeyError` para um medicamento
inexistente, mas o update sync do worker trata um documento ausente como novo (usa
`now()` para `created_at` e o indexa). Como as duas implementações são cópias
separadas, um ticket UPDATE aprovado para um medicamento concorrentemente deletado
o ressuscita via worker, enquanto a mesma operação pela API falharia — uma
divergência de comportamento originada da duplicação dos repositórios.

### 7. `get_es_client` cria/destrói cliente ES por requisição
**Arquivo:** `app/core/dependencies.py:66` · **CONFIRMED**

Toda chamada a qualquer endpoint de medicamento constrói um novo
`AsyncElasticsearch` em `get_es_client` e o fecha no `finally`, então cada
requisição paga o custo completo de setup/teardown do pool de conexões em vez de
reusar um cliente pooled. Sob carga, isso adiciona latência e recicla conexões
TCP/HTTP. O engine/sessionmaker são cacheados via `lru_cache` (linhas 42-49); o
cliente ES deveria ser um singleton cacheado em nível de módulo, fechado no shutdown.

### 8. `mark_read` carrega a lista inteira só para autorizar, depois refaz o fetch
**Arquivo:** `app/services/notification_service.py:35` · **CONFIRMED**

Para marcar uma notificação como lida, `mark_read` chama `list_for_recipient`
(buscando todas as notificações do destinatário) para achar um id, e depois chama
`mark_read`, que faz um segundo `get` por id. Para um destinatário com muitas
notificações, isso carrega todas as linhas a cada toggle de leitura. Um único
`get`-por-id que também cheque `recipient_id` faria a verificação de posse e a
atualização em uma só ida ao banco.

### 9. Lista de campos do medicamento duplicada em 4 lugares
**Arquivo:** `app/services/medication_service.py:103` · **CONFIRMED**

A mesma lista de quatro campos (`nome`/`descricao`/`laboratorio`/`composicao`) é
escrita à mão em `_payload`, em `EsMedicationRepository.create/update`, em
`SyncMedicationRepository` + `_MEDICATION_FIELDS`, e no `_MAPPING` do Elasticsearch.
Adicionar ou renomear um campo exige editar todos esses pontos em sincronia; esquecer
um produz documentos com campos perdidos/resquícios. Uma constante compartilhada ou
um serializer único deveria alimentar todos eles.

### 10. `create`/`update`/`delete` repetem o mesmo role-branch
**Arquivo:** `app/services/medication_service.py:60` · **CONFIRMED**

Os três métodos de escrita duplicam a mesma estrutura
`if actor.role in _DIRECT_WRITE_ROLES: <escrita direta> else: return self._open_ticket(...)`,
diferindo apenas na action e no payload. Uma futura mudança na regra de roteamento
(ex.: um novo nível de role ou um hook de auditoria) precisa ser aplicada de forma
idêntica em três lugares, e é fácil atualizar um e esquecer os outros. Um único
helper de dispatch parametrizado por action/payload/callable-de-escrita-direta
colapsaria os três.

---

## Candidato refutado

**`app/services/ticket_service.py:50`** — Alegava-se que `approve()` enfileira
`apply_ticket_task` antes do commit de APPROVED e que o worker nunca revalida o
status, causando uma corrida de lost-update/stale-read. **REFUTADO:** a sequência
alegada exigiria o worker commitar `status=APPLIED` antes de a requisição web
commitar `status=APPROVED`, o que é impossível — o `flush` do `UPDATE ... status=APPROVED`
mantém um lock de linha no Postgres até o commit da requisição, e o worker fica
bloqueado nesse lock. (O risco residual, com nuance diferente, está capturado no
achado #3.)
