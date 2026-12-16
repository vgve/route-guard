# C4 Level 2 — Containers

Local MVP. Python — нативный process; все источники и observability запущены.

```mermaid
flowchart TB
    user["Person: operator / engineer"]
    ui["Container: browser / HTML UI"]
    api["Container: FastAPI / LangGraph / local encoder"]
    pg[("Container: PostgreSQL / tickets")]
    q[("Container: Qdrant / instructions")]
    n[("Container: Neo4j / equipment regulations")]
    j["Container: Jaeger / ephemeral traces"]
    p["Container: Prometheus"]
    g["Container: Grafana OSS"]
    llm["Native service: Ollama / Qwen3 1.7B"]
    user --> ui
    ui -->|"loopback HTTP / JSON"| api
    api -->|"SQL, parameterized"| pg
    api -->|"ACL-filtered retrieval"| q
    api -->|"Parameterized Cypher"| n
    api -.->|"ENABLE_GENERATION=1: authorized PDF excerpt, loopback :11434"| llm
    llm -.->|"JSON answer; API attaches source citation"| api
    api -->|"OTLP / allowlisted attributes"| j
    p -->|"scrape /metrics, service token"| api
    g -->|"PromQL"| p
```

Ollama запускается нативно, отдельно от Compose. Её вызов выполняется после
PDF retrieval и проверок прав. При недоступности модели API сохраняет исходные
результаты поиска. Подробности: [ADR-0007](../../adr/0007-optional-local-generation.md).
