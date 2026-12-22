# C4 Level 1 — Context

Локальный MVP с опциональным генеративным ответом по PDF. В runtime внешние
облачные API не используются; Ollama — локальный компонент системы.

```mermaid
flowchart LR
    user["Person: operator / engineer"]
    admin["Person: владелец локального стенда"]
    router["System: Secure Semantic Router"]
    artifacts["External: package/model/image registries"]
    user -->|"Запрос; черновик; итог; уточнение"| router
    admin -->|"Seed, настройка, диагностика"| router
    artifacts -.->|"Только предварительная подготовка offline artifacts"| admin
```

ERP/CRM не подключены. Synthetic seed — часть проекта, не корпоративный экспорт.
