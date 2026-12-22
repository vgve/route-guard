# Детальные диаграммы

Диаграммы описывают local MVP. Все три source integrations и observability
проверены; browser load/negative login проверены.

## C4 Level 3 — Components backend

```mermaid
flowchart LR
    http["API / Pydantic / body limit"]
    auth["IdentityService / server roles"]
    flow["LangGraph / conditional edges"]
    model["EmbeddingRouter / local model"]
    pending["ExpiringStore / owner + TTL"]
    sql["TicketHandler / fixed SQL"]
    vector["InstructionHandler / filtered Qdrant"]
    regulations["RegulationsHandler / fixed Cypher"]
    obs["Telemetry / allowlisted spans and metrics"]
    output["Output allowlist / validation"]
    http --> stream["query_events / queue 16 / request-local sink"]
    stream --> ui["UI: draft / final / fallback"]
    gen -->|"delta"| stream
    output -->|"sources before PDF generation"| stream
    flow -->|"done result"| stream
    http --> auth
    http --> flow
    flow --> auth
    flow --> model
    flow --> pending
    flow --> sql
    flow --> vector
    flow --> regulations
    flow --> obs
    sql --> output
    vector --> output
    regulations --> output
    output -.->|"flag + successful PDF only"| gen["LocalAnswerGenerator / Ollama :11434"]
```

## C4 Level 4 — Code: clarification store

```mermaid
classDiagram
    class ExpiringStore {
        float ttl
        int capacity
        dict _items
        Lock _lock
        put(owner, value) str
        get(token, owner, consume) T
        _prune()
        _key(token) str
    }
    class PendingValue {
        str masked_query
        tuple candidates
    }
    class Workflow {
        validate_input(state)
        clarify(state)
        authorize(state)
    }
    Workflow --> ExpiringStore : owner-bound single-use
    ExpiringStore --> PendingValue : TTL 300 seconds
```

`PendingValue` — концептуальное имя tuple, не отдельный Python class.
В коде `_items` хранит `(deadline, owner, value)` по SHA-256 token.
Повторная авторизация расположена после consume, до execute.

## Deployment

Фактически запущены native Python 3.12.16 API, CPU encoder и все 6 контейнеров.
Evidence — reports/system-v1.md; RAM budgets — не реальное потребление.

```mermaid
flowchart TB
    subgraph mac["macOS M4 Pro / 24 GiB"]
        browser["Browser"]
        api["Native Python 3.12.16 / CPU encoder"]
        files["models directory / prepared snapshot"]
        subgraph vm["Colima: 4 CPU / 8 GiB"]
            pg["PostgreSQL :5432"]
            q["Qdrant :6333"]
            n["Neo4j :7687 / :7474"]
            obs["Jaeger :16686 / Prometheus :9090 / Grafana :3000"]
        end
        browser -->|"127.0.0.1:8000 POST / SSE or JSON"| api
        api --> files
        api -->|"loopback forwarded ports"| pg
        api --> q
        api --> n
        api --> obs
        api -.->|"optional, loopback :11434"| ollama["Native Ollama / Qwen3 1.7B"]
    end
```

## Sequence: успешный SQL запрос

```mermaid
sequenceDiagram
    actor U as User
    participant A as API
    participant W as LangGraph
    participant E as Local encoder
    participant P as PostgreSQL
    U->>A: query + opaque bearer
    A->>W: invoke
    W->>W: authenticate, validate/mask
    W->>E: classify query
    E-->>W: selected ticket_status
    W->>W: authorize route
    W->>P: fixed SELECT(id, server role), timeout
    P-->>W: ACL-filtered row
    W->>W: final ACL, output allowlist
    W-->>A: structured result + source
    A-->>U: SSE done or legacy JSON
```

## Sequence: уточнение

```mermaid
sequenceDiagram
    actor U as User
    participant W as LangGraph
    participant S as ExpiringStore
    U->>W: authenticated ambiguous query
    W->>S: put(owner, masked query, candidates), TTL 300 s
    W-->>U: clarification_id + candidates
    U->>W: bearer + clarification_id + selected_route
    W->>W: authenticate again
    W->>S: atomic owner-bound consume
    S-->>W: original query + candidates
    W->>W: validate choice, authorize server role
    alt allowed
        W-->>U: handler result
    else forbidden
        W-->>U: forbidden, no handler call
    end
```

Изменённый query вместо selected_route проходит classify заново.

## Sequence: ограниченный retry

```mermaid
sequenceDiagram
    participant W as LangGraph
    participant H as Read-only handler
    W->>H: attempt 1 (3 s budget)
    H-->>W: transient error / timeout
    W->>W: wait 100 ms
    W->>H: attempt 2 (3 s budget)
    alt recovered
        H-->>W: output
        W->>W: validate_output
    else failed
        H-->>W: error
        W->>W: source_unavailable, no source fallback
    end
```

## ER — логическая схема данных

```mermaid
erDiagram
    EQUIPMENT ||--o{ TICKET : concerns
    EQUIPMENT ||--o{ REGULATION_EDGE : has
    DOCUMENT ||--o{ REGULATION_EDGE : referenced
    DOCUMENT ||--|{ CHUNK : contains
    TICKET {
        string id PK
        string equipment_id FK
        string status
        string_array allowed_roles
    }
    EQUIPMENT {
        string id PK
        string_array allowed_roles
    }
    DOCUMENT {
        string id PK
        string version
        string_array allowed_roles
    }
    CHUNK {
        string id PK
        string document_id FK
        string text
        float_array embedding
        string_array allowed_roles
    }
    REGULATION_EDGE {
        string equipment_id FK
        string document_id FK
    }
```

TICKET имеет физическую SQL-схему, Equipment/Document — Neo4j, chunk/payload —
Qdrant. Cross-store FK — логические ограничения seed, не distributed SQL
constraints. Короткая инструкция = один chunk.

## Knowledge graph — фрагмент фактического explicit seed

```mermaid
flowchart LR
    X["Equipment X"] -->|"HAS_REGULATION"| D1["Document DOC-001"]
    X -->|"HAS_REGULATION"| D2["Document DOC-002"]
    Y["Equipment Y"] -->|"HAS_REGULATION"| D5["Document DOC-005"]
    Z["Equipment Z"] -->|"HAS_REGULATION"| D9["Document DOC-009"]
```

Depth=1, максимум 5 результатов. Полный путь возвращается только при доступе
ко всем его узлам; нет автоматического knowledge extraction.

## Sequence: PDF и потоковый черновик

```mermaid
sequenceDiagram
    participant U as Browser UI
    participant A as API / SSE queue
    participant W as LangGraph
    participant G as LocalAnswerGenerator
    participant O as Ollama
    U->>A: POST query + Bearer + Accept text/event-stream
    A->>W: query_result / lock / deadline
    W->>W: authenticate, classify, authorize, retrieve, validate_output
    alt authorized successful PDF and generation enabled
        W-->>A: emit sources
        A-->>U: sources (original excerpts)
        W->>G: generate(query, authorized items)
        G->>O: GET tags / verify pinned digest
        G->>O: POST chat, stream=true
        loop NDJSON chunks
            O-->>G: content fragment
            G->>G: bounded parsing / decode answer prefix
            G-->>A: emit delta
            A-->>U: delta / unverified draft
        end
        G->>G: validate completion, answer and citations
        G-->>W: generation ok or unavailable / insufficient_context
    end
    W-->>A: result
    A->>A: trace_id / telemetry.finish
    A-->>U: done (full result)
    U->>U: replace accepted draft or remove it and keep excerpts
```

При forbidden/unauthenticated нет sources/delta; приходит только done со статусом.
При инфраструктурной ошибке потока приходит error; EOF без terminal event — обрыв.
Если общий workflow timeout завершился controlled_error, done может не содержать
ранее отправленные items; UI заменяет структурированный результат финальным объектом.

## Sequence: отмена потока

```mermaid
sequenceDiagram
    participant U as Browser
    participant A as StreamingResponse
    participant P as Producer / workflow
    participant O as Ollama HTTP
    U->>A: disconnect / AbortController
    A->>P: cancel task, await cleanup
    P->>O: close HTTP stream
    P->>P: release query lock / reset ContextVar
    U->>U: clear draft / ignore stale events
```

Отмена HTTP не является доказательством немедленной остановки вычислений Ollama.
