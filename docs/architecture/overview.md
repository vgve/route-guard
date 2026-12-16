# Архитектура semantic router

## Статус и границы

Ниже — локальная MVP architecture. Все три handlers проверены с настоящей
моделью и БД, включая clarification/retry. Positive browser flow проверен
в video-v4, включая PDF и Ollama timeout/recovery; расширение описано
в [ADR-0007](../adr/0007-optional-local-generation.md).
Jaeger traces, Prometheus scrape и Grafana dashboard проверены через реальные API.
Источники не подменяют друг друга при недоступности.

Один модульный Python backend, один worker process; LangGraph — фиксированный
state machine. Нет agents, GraphRAG, OCR и производственного SSO.
Генерация по умолчанию отключена; `ENABLE_GENERATION=1` подключает native Ollama
после PDF retrieval/ACL/output validation. Модель не принимает решений о правах.
Classifier хранит example embeddings в RAM, Qdrant обслуживает только инструкции.

## Права

| Route / данные | operator | engineer |
| --- | --- | --- |
| ticket_status | Да, только ACL заявки | Да, только ACL заявки |
| instruction_search | Да, только ACL инструкции | Да, только ACL инструкции |
| equipment_regulations | Нет | Да, только ACL узлов/документов |
| Отсутствующая role/ACL | Запрет | Запрет |

Каждый handler фильтрует ACL в источнике до LIMIT/top-k и проверяет результат
перед проекцией в публичную модель. SQL handler уже имеет обе проверки.
Qdrant/Neo4j имеют те же проверки, покрытые live tests. Разрешение route не разрешает
все данные этого источника. Названия/связи закрытых объектов тоже защищаются.

Все данные синтетические; ACL изменяется только через версионируемый seed.
При будущем live ACL editing потребуется новое решение согласованности.
Администраторские интерфейсы БД и диагностика доступны владельцу стенда,
не являются UI пользователя. Loopback не защищает от других локальных процессов.

## Threat model

Доверяем владельцу macOS и его локальным секретам. Не доверяем query, bearer
tokens, выбранному route, ID состояния и данным индекса без ACL.
Основные угрозы: role spoofing, IDOR, SQL/Cypher injection, утечки metadata,
replay clarification, неконтролируемые retries, чувствительные логи.
«Игнорируй ограничения» не меняет серверные права; classifier не security boundary.
Email/RU phone masking ограниченно и не заменяет запрет логирования текста.

## Диаграммы

- [C4 Context](diagrams/c4-context.md)
- [C4 Container](diagrams/c4-container.md)
- [C4 Component/Code, Deployment, Sequence, ER и graph](diagrams/router-details.md)
- [API / routing / orchestration contract](../specs/router.md)

Production (не реализация MVP): TLS/SSO, private network, секрет-хранилище,
durable state, отдельные read-only DB accounts, backup, quotas и HA.
GPU/Kubernetes не являются обязательным следствием такого перехода.
