# C4 Level 1 — Context

Target MVP, реализация поэтапная. В runtime внешние API отсутствуют.

```mermaid
flowchart LR
    user["Person: operator / engineer"]
    admin["Person: владелец локального стенда"]
    router["System: Secure Semantic Router"]
    artifacts["External: package/model/image registries"]
    user -->|"Запрос; результат; уточнение"| router
    admin -->|"Seed, настройка, диагностика"| router
    artifacts -.->|"Только предварительная подготовка offline artifacts"| admin
```

ERP/CRM не подключены. Synthetic seed — часть проекта, не корпоративный экспорт.
