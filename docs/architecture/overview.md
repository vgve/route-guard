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

## Потоковый ответ

UI использует POST `/api/query` с Bearer и `Accept: text/event-stream`.
После успешного разрешённого PDF retrieval событие `sources` передаёт выдержки,
`delta` дополняет явно помеченный непроверенный черновик. `done` содержит полный
результат с trace ID: принятый текст заменяет черновик; при неуспехе генерации
черновик удаляется, выдержки остаются. `error` или EOF без terminal event также
удаляют черновик. Проверка структуры и citations не доказывает достоверность.

Без SSE-заголовка сохраняются JSON и прежние HTTP-коды. В открытом SSE бизнес-ошибки
передаются через `done.status` при HTTP 200; валидация тела до открытия потока
остаётся JSON-ошибкой. SQL, graph и clarification получают `done` без LLM.
Новый запрос, login/logout и disconnect отменяют предыдущий поток; автоповтора нет.
Контракт: [API](../specs/router.md), решение: [ADR-0008](../adr/0008-streaming-drafts.md).

## Исполнение потока

main.py выбирает JSON или StreamingResponse. query_events запускает producer;
query_result сохраняет общий telemetry span, а execute_query — lock и timeout.
streaming.py содержит ContextVar event_sink и emit. workflow.py публикует sources,
generation.py разбирает NDJSON и публикует delta. Финальное событие отправляется
после workflow и telemetry.finish. При disconnect finally отменяет producer и
ожидает cleanup под shield. Очередь 16 ограничивает буферизацию медленного клиента.
Отдельных метрик времени первого токена и числа токенов пока нет.

Исторические browser/video и live evidence выше относятся к версии до SSE;
актуальные автоматические проверки: [streaming-v1](../reports/streaming-v1.md).

## Отображение результатов

UI показывает разрешённые результаты поиска карточками. PDF-карточка содержит
название, исходный текст, файл и страницу; данные SQL и графа также читаются
без JSON. Технический ответ и trace ID доступны в закрытом по умолчанию `details`.
Карточки появляются уже на событии `sources`, сохраняются при отказе генерации
или обрыве и очищаются при новом запросе/выходе. Все поля вставляются как текст.
