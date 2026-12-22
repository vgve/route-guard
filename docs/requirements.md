# Требования маршрутизатора

Новая baseline заменяет требования ingestion/retrieval прежней темы.
Статус исполнения — в [traceability](traceability.md), а не в этой таблице.

| ID | Требование | Acceptance criteria |
| --- | --- | --- |
| AUTH-01 | Серверная идентификация | Без session token — 401; role в request запрещена; неверный пароль не выдаёт token |
| AUTH-02 | Deny-by-default | Operator не исполняет graph route, включая выбранный при уточнении; неизвестная роль запрещена |
| DATA-01 | SQL ticket handler | Из PostgreSQL возвращается доступная заявка; неизвестная и запрещённая дают одинаковый not_found |
| DATA-02 | Vector handler | Qdrant фильтрует ACL до top-k; финальная проверка не выдаёт закрытый текст/metadata |
| DATA-03 | Graph handler | Параметризованный Cypher возвращает только разрешённые документы и реальные пути; неизвестная модель — not_found |
| ROUTE-01 | Semantic routing | Три интента определяются pretrained encoder, score не называется вероятностью |
| ROUTE-02 | Abstention | Low score → unsupported; малый margin → clarification; validation не смешивается с test |
| FLOW-01 | Stateful branching | LangGraph содержит условные рёбра, handler, terminal outcomes |
| FLOW-02 | Рабочее уточнение | Владелец может выбрать предложенный route либо изменить запрос; TTL 5 минут; replay/чужой ID отклоняется |
| FLOW-03 | Bounded retry | Только временные сбои, максимум 2 попытки по 3 s, одна задержка; нет source substitution |
| SEC-01 | Fixed queries | SQL/Cypher injection передаётся параметром или отклоняется; структура запросов постоянна |
| SEC-02 | Limits | 500 символов, 8 KiB HTTP body, максимум 5 результатов, timeouts |
| SEC-03 | Privacy | Нет текста запросов, passwords/tokens в обычных логах/trace attributes; email и RU phone маскируются, прочие PII не гарантируются |
| SEC-04 | Local isolation | Порты loopback, secrets вне Git, fault injection только opt-in demo/test |
| OBS-01 | Traces | Trace ID связывает стадии, длительности и outcomes без чувствительного содержимого |
| OBS-02 | Metrics | Request/handler latency, outcomes, retries, route counts видны в Prometheus/Grafana |
| UI-01 | Web demo | Login, query, route/result/source, clarification, safe errors и trace ID |
| SEED-01 | Воспроизводимые данные | 12 инструкций, 3 модели, заявки, явные ACL и graph edges; повторный seed без дублей |
| EVAL-01 | Классификация | Macro-F1, confusion matrix, coverage, selective accuracy, clarification/OOS на независимом test |
| PERF-01 | Нагрузка | RPS/p50/p95/errors по route; длительность, concurrency, warmup, данные, ресурсы |
| OFF-01 | Offline | После подготовки E2E с ограниченным внешним доступом; метод и ограничения записаны |
| REP-01 | Reproducibility | Lockfile, pinned model revision и image digests с ARM64 evidence |
| DOC-01 | Защита | C4 L1–4, Deployment/Sequence/ER, ADR с 3 альтернативами, demo 5–7 минут |
| PDF-01 | Индексация PDF | Текст извлекается из файлов; manifest ACL, SHA-256, page/chunk provenance; прежний индекс сохраняется |
| GEN-01 | Опциональная локальная LLM | ENABLE_GENERATION=1 вызывает Ollama только после успешного разрешённого PDF retrieval; pinned digest, deadline 30 s, server citations; при ошибке исходные items сохраняются |

| ID | Требование | Acceptance criteria |
| --- | --- | --- |
| STREAM-01 | Потоковый черновик | sources только после разрешённого PDF retrieval; delta помечен непроверенным; done принимает текст либо удаляет черновик |
| STREAM-02 | Отмена и ошибки | Обрыв удаляет черновик; новый запрос/logout отменяет поток; поздние события не меняют UI; нет автоматического replay |
| STREAM-03 | Совместимость | JSON без Accept сохраняет HTTP-коды; SSE передаёт бизнес-статус в done; фиксированы лимиты и таймауты |

Уточнение AUTH-01: отсутствие token даёт HTTP 401 в JSON-режиме;
в уже открытом SSE — done.status=unauthenticated при HTTP 200.


## Изменение: потоковый UI

Текущий режим: SSE-черновик с финальной проверкой; JSON API сохранён.
См. [контракт](specs/router.md), [ADR-0008](adr/0008-streaming-drafts.md)
и [проверки streaming](reports/streaming-v1.md).

| ID | Требование | Acceptance criteria |
| --- | --- | --- |
| STREAM-01 | Потоковый черновик | sources только после разрешённого PDF retrieval; delta помечен непроверенным; done принимает текст либо удаляет черновик |
| STREAM-02 | Отмена и ошибки | Обрыв удаляет черновик; новый запрос/logout отменяет поток; поздние события не меняют UI; нет автоматического replay |
| STREAM-03 | Совместимость | JSON без Accept сохраняет HTTP-коды; SSE передаёт бизнес-статус в done; фиксированы лимиты и таймауты |

Уточнение AUTH-01: отсутствие token даёт HTTP 401 в JSON-режиме;
в уже открытом SSE — done.status=unauthenticated при HTTP 200.
