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
    user --> ui
    ui -->|"loopback HTTP / JSON"| api
    api -->|"SQL, parameterized"| pg
    api -->|"ACL-filtered retrieval"| q
    api -->|"Parameterized Cypher"| n
    api -->|"OTLP / allowlisted attributes"| j
    p -->|"scrape /metrics, service token"| api
    g -->|"PromQL"| p
```
