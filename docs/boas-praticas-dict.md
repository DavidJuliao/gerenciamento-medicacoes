# Boas práticas com `dict` em Python tipado

> Relatório dos ajustes feitos no payload de medicamento + regras destiladas para
> reutilizar em projetos onde a IA gera muito código baseado em `dict`.

## 1. Resumo executivo

O código usava dicionários genéricos (`dict[str, object]` e `dict[str, Any]`) para
carregar dados de **forma conhecida** (os campos de um medicamento). Isso é o smell
de *stringly-typed record* / *primitive obsession*: o type checker não conhece as
chaves, typos passam batido, e a mesma lista de campos acaba reescrita à mão em
vários lugares.

A refatoração adotou um princípio simples:

- **Tipe o miolo:** forma conhecida vira `TypedDict` (`MedicationPayload`).
- **Aceite genérico nas fronteiras:** parâmetros de leitura usam `Mapping[str, object]`.
- **`dict`/tipos frouxos só na serialização:** coluna JSONB e travessia Celery/Redis.

Resultado: typo em chave virou **erro de mypy** (antes era silencioso), a lista de
campos passou a ter **fonte única**, e as assinaturas passaram a declarar um
contrato **read-only** onde não há mutação.

---

## 2. Os ajustes (❌ antes / ✅ depois)

### 2.1 Forma conhecida → `TypedDict`, não `dict[str, object]`

O payload tem 4 campos fixos. Modelá-lo como dicionário genérico deixa qualquer
typo de chave passar.

```python
# ❌ antes — o retorno é um saco de chaves; "nom" compila normalmente
def _payload(data: MedicationData) -> dict[str, object]:
    return {
        "nome": data.nome,
        "descricao": data.descricao,
        "laboratorio": data.laboratorio,
        "composicao": data.composicao,
    }
```

```python
# ✅ depois — app/domain.py
class MedicationPayload(TypedDict):
    nome: str
    descricao: str
    laboratorio: str
    composicao: str

# ✅ depois — app/services/medication_service.py
def _payload(data: MedicationData) -> MedicationPayload:
    return {
        "nome": data.nome,
        "descricao": data.descricao,
        "laboratorio": data.laboratorio,
        "composicao": data.composicao,
    }
```

**Prova do ganho:** trocar `"nome"` por `"nom"` no `_payload` agora falha no mypy:

```
error: Missing key "nome" for TypedDict "MedicationPayload"  [typeddict-item]
error: Extra key "nom" for TypedDict "MedicationPayload"     [typeddict-unknown-key]
```

Com `dict[str, object]`, esse mesmo erro passaria despercebido até explodir em runtime.

---

### 2.2 Parâmetro de leitura → `Mapping[str, object]`, não `dict[...]`

Para o `TypedDict` fluir pelas assinaturas, a fronteira de escrita precisou trocar
`dict` por `Mapping`. Há dois motivos:

1. **Invariância:** `dict[K, V]` é invariante, então um `TypedDict` **não** é
   atribuível a `dict[str, object]`. `Mapping[K, V]` é covariante no valor, então o
   `TypedDict` **é** aceito. Sem essa troca, `_payload() -> MedicationPayload` não
   passaria por `create(payload: dict[str, object])`.
2. **Contrato read-only:** `Mapping` não expõe escrita, então a assinatura passa a
   declarar "não vou mutar o seu dicionário".

```python
# ❌ antes — app/repositories/protocols.py
async def create(
    self,
    action: TicketAction,
    medication_id: str | None,
    payload: dict[str, object],
    requested_by: UUID,
) -> Ticket: ...
```

```python
# ✅ depois — app/repositories/protocols.py (idem em app/tasks/ticket_tasks.py)
async def create(
    self,
    action: TicketAction,
    medication_id: str | None,
    payload: Mapping[str, object],
    requested_by: UUID,
) -> Ticket: ...
```

---

### 2.3 `dict[str, Any]` → `Mapping[str, object]`

`dict[str, Any]` é o pior caso: perde a forma **e** desliga a checagem dos valores
(`Any` contamina tudo que toca). Trocar por `object` mantém o checker ligado — para
usar um valor, você é obrigado a estreitar o tipo antes.

```python
# ❌ antes — app/tasks/worker_data.py
def create(self, medication_id: str, payload: dict[str, Any]) -> dict[str, Any]:
    ...
```

```python
# ✅ depois — app/tasks/worker_data.py
def create(self, medication_id: str, payload: Mapping[str, object]) -> dict[str, Any]:
    ...
```

> Nota: o **retorno** `dict[str, Any]` do `.get()` do Elasticsearch continua frouxo
> de propósito — é a leitura de um `_source` genuinamente dinâmico (fronteira). Ver regra 5.

---

### 2.4 Fonte única do conjunto de campos

A lista dos 4 campos estava reescrita à mão em vários pontos (raiz de um achado de
review sobre duplicação). Derivá-la do próprio `TypedDict` a torna única.

```python
# ❌ antes — app/tasks/worker_data.py (uma cópia entre várias)
_MEDICATION_FIELDS = ("nome", "descricao", "laboratorio", "composicao")
```

```python
# ✅ depois — app/tasks/worker_data.py
from app.domain import MedicationPayload

_MEDICATION_FIELDS = tuple(MedicationPayload.__annotations__)
```

Agora adicionar/renomear um campo é feito num lugar só (o `TypedDict`), e a tupla
acompanha automaticamente.

---

### 2.5 Cópia defensiva ao materializar

Como `Mapping` é read-only, ao guardar o payload num estado mutável (coluna do
modelo) materializamos com `dict(...)`. Além de satisfazer o tipo concreto da
coluna, isso **isola** o estado persistido de mutações posteriores do chamador.

```python
# ❌ antes — app/repositories/ticket_repo.py
row = TicketModel(action=action, medication_id=medication_id,
                  payload=payload, requested_by=requested_by)
```

```python
# ✅ depois — app/repositories/ticket_repo.py
row = TicketModel(action=action, medication_id=medication_id,
                  payload=dict(payload), requested_by=requested_by)
```

---

### 2.6 `cast` só na fronteira de desserialização

Ser honesto: **um** `cast` permanece — o valor lido da coluna JSONB chega como
`object` e não há como o checker saber sua forma estaticamente. O ganho é que ele
deixou de ser um tipo frouxo espalhado e virou uma narrowing **única, localizada e
precisa**, exatamente no ponto onde o dado externo entra no sistema.

```python
# ✅ depois — app/tasks/ticket_tasks.py
payload = cast("Mapping[str, object]", ticket["payload"])
```

Um `cast` num boundary de desserialização é legítimo. `cast` para "calar o checker"
no meio da lógica de negócio não é.

---

## 3. Tabela de decisão rápida

| Situação | Use | Por quê |
|---|---|---|
| Forma conhecida e fixa (sem validação em runtime) | `TypedDict` | Chaves/valores checados estaticamente; custo zero em runtime |
| Forma conhecida **com** validação/coerção em runtime | `dataclass` ou `pydantic` | Valida entrada externa, não só tipa |
| Parâmetro que **só lê** o mapeamento | `Mapping[K, V]` | Aceita mais tipos (inclui `TypedDict`); declara read-only |
| Parâmetro que **muta** o argumento do chamador | `MutableMapping[K, V]` | Promete escrita sem exigir `dict` concreto |
| Retorno, ou estado que você possui e vai mutar | `dict[K, V]` | Tipo concreto, todos os recursos disponíveis |
| Precisa ficar frouxo, mas quer manter o checker | `dict[str, object]` | `object` força narrow; `Any` não |
| Dado externo dinâmico de verdade (JSON de terceiros) | `dict[str, Any]` só na borda | Aceitável no ponto de entrada; tipe logo em seguida |

Princípio-guia: **aceite o mais genérico na entrada, retorne o mais específico** —
e concentre a frouxidão nas fronteiras de serialização.

---

## 4. Regras destiladas (prontas para virar rule de IA)

1. **Forma conhecida ⇒ tipo estruturado.** Use `TypedDict` (ou `dataclass`/`pydantic`),
   nunca `dict[str, object]` "cru" para dados cujos campos você conhece.
2. **`Any` é último recurso.** Prefira `object` quando precisar ficar genérico — o
   checker continua ligado e força você a estreitar antes de usar o valor.
3. **Variância nas assinaturas.** Parâmetro que só lê ⇒ `Mapping[K, V]`; que muta o
   argumento ⇒ `MutableMapping[K, V]`; retorno/estado próprio ⇒ `dict[K, V]`.
4. **Fonte única de campos.** Derive listas/tuplas de campos do tipo
   (`tuple(MeuTypedDict.__annotations__)`) em vez de copiá-las à mão.
5. **Frouxo só na borda.** `dict`/`Any` são aceitáveis em fronteiras de serialização
   (JSON, JSONB, filas Celery/Redis). Tipe o miolo do domínio.
6. **`cast` é para desserialização, não para silenciar.** Permita `cast` apenas ao
   receber dado externo, de forma única, localizada e precisa — nunca no meio da
   lógica só para o checker parar de reclamar.
7. **Cópia defensiva.** Ao guardar um `Mapping` recebido em estado mutável,
   materialize com `dict(...)`.
8. **`collections.abc.Mapping`, não `typing.Mapping`** (este último está deprecado).

---

## 5. Como aplicar como rule

- Cole a **seção 4** num `CLAUDE.md` / arquivo de regras do projeto para orientar a
  geração de código.
- Ative `mypy` em modo estrito como gate (ex.: `[tool.mypy] strict = true` no
  `pyproject.toml`). É o mypy que transforma essas regras em verificação real — sem
  ele, tipar é só decoração.
- Opcional: use `ruff` para pegar imports não usados e `Any` acidental.

> Sem o checker estrito rodando no CI, `TypedDict`/`Mapping` viram apenas comentário
> bonito. O par **tipos precisos + mypy estrito** é o que entrega a segurança.
