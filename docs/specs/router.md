# Контракт API, маршрутизации и локальной генерации

## HTTP API (все три sources проверены)

`GET /health/live`: 200 `{"status":"ok"}` — только liveness.
`ENABLE_ROUTER=0` оставляет business endpoints в `503 not_configured`.

`POST /api/login`: `{"username":"operator","password":"<local secret>"}`.
Server-side mapping username→role; 200 содержит bearer `access_token`, TTL 1800.
Неверные credentials → 401, максимум 10 login attempts/минуту на весь локальный
процесс → 429. Passwords из environment, разных demo пользователей нельзя
настроить с одинаковым паролем. Нет public registration.

`POST /api/logout`: bearer отзывается, повторный logout безопасен.

`POST /api/query`, header `Authorization: Bearer ...`:

```json
{"query":"Какой статус заявки ТО-104?"}
```

Уточнение (один из вариантов):

```json
{"clarification_id":"<opaque ID>","selected_route":"ticket_status"}
```

```json
{"clarification_id":"<opaque ID>","query":"Нужен статус заявки ТО-104"}
```

Нельзя одновременно выбирать route и менять query. Role и неизвестные поля
запрещены Pydantic. Expired/foreign/replayed ID → 422 без раскрытия владельца.
Selected route без clarification ID запрещён. После выбора — authorization.

Результат `ok`: `route`, `items`, каждый item содержит `source.system/source.id`.
Другие outcomes: `clarify` (candidates/ID/TTL), `unsupported`, `not_found`,
`invalid_input`, `forbidden`, `source_unavailable`, `controlled_error`.
Неизвестная и недоступная заявка одинаковы: `not_found`, пустой items.
Неаутентифицированный query → 401, forbidden → 403, invalid → 422,
busy → 429, source unavailable → 503. ALL_SOURCES=1 включает все handlers;
SQL-only compatibility mode даёт 501 для остальных. Trace ID берётся из
настоящего OpenTelemetry context и связывает ответ с Jaeger trace.
`GET /metrics` требует отдельный service token; user bearer туда не подходит.
`GET /api/info` сообщает `demo_mode` и `generation_enabled`, без секретов.

### Потоковый режим

Тот же `POST /api/query` с JSON body, Bearer и `Accept: text/event-stream`
возвращает SSE. Без этого заголовка сохраняются JSON и HTTP-коды выше.
UI использует `fetch` и `ReadableStream`, поскольку запрос требует POST и Bearer.
Формат событий соответствует [SSE](https://developer.mozilla.org/en-US/docs/Web/API/Server-sent_events/Using_server-sent_events);
поток Ollama разбирается как [NDJSON](https://github.com/ollama/ollama/blob/main/docs/api/streaming.mdx).

- `sources`: проверенные исходные `items`, `status`, `route` перед PDF-генерацией;
- `delta`: `{"text":"фрагмент"}` — дополнение непроверенного черновика;
- `done`: полный прежний объект результата, включая `trace_id` и `generation`;
- `error`: безопасный `{"status":"controlled_error"}` при ошибке самого потока.

Каждое событие завершается пустой строкой; data — однострочный JSON.
Комментарии `: connected` и `: keep-alive` не несут данных пользователя.
После открытия SSE HTTP-код — 200; бизнес-ошибки, включая unauthenticated,
forbidden и busy, передаются в `done.status`. Ошибки валидации тела до открытия
потока сохраняют JSON/HTTP-код. Неавторизованные запросы не получают sources/delta.
Отсутствие `done`/`error` перед EOF считается обрывом, а не успешным ответом.

Черновик имеет явную пометку до финальной проверки. При generation != ok,
error или обрыве UI удаляет его и оставляет уже полученные выдержки.
Новый запрос, смена пользователя или logout отменяют прежний поток; поздние
события не обновляют UI. Автоматического reconnect/retry нет, в том числе
для одноразовых clarification ID. Заголовки: no-store, X-Accel-Buffering: no.
При отмене producer завершается, HTTP-поток Ollama закрывается, query lock
освобождается. Очередь: максимум 16 событий с backpressure.

### PDF и генеративный ответ

`instruction_search` читает `instructions_pdf_v1`. Каждый `source` содержит
`system=qdrant`, `id`, `version`, `format=pdf`, `file`, `page`, `sha256`, `chunk_id`.

При `ENABLE_GENERATION=1`, успешном PDF retrieval и непустых `items`
в ответ добавляется объект `generation`:

- `status`: `ok`, `unavailable` или `insufficient_context`;
- `model`: `qwen3:1.7b`;
- при `ok`: `model_digest`, `text`, `citations` с PDF provenance от сервера.

`ENABLE_GENERATION=0` или отсутствие флага оставляет режим retrieval-only,
без поля `generation`. SQL/graph, clarification, forbidden, not_found
не вызывают LLM. Генератор обращается к локальной Ollama на `127.0.0.1:11434`,
сверяет pinned digest до передачи лучшей разрешённой выдержки.
Недоступность модели/невалидный ответ сохраняют `status=ok` и исходные `items`;
`generation.status=unavailable` сообщает об исходе отдельного этапа.
Полный протокол: [ADR-0007](../adr/0007-optional-local-generation.md).

## Routing protocol

Model/revision — ADR-0004. Query и route examples: `query: ` prefix;
cosine normalized embeddings, route score = maximum по его примерам.
Threshold и margin обязательны через environment; v1 validation дал .87/.035.
Defaults намеренно нет: параметры запуска фиксируются явно. Low score → unsupported; small gap →
clarify с двумя кандидатами; иначе selected. Similarity — не probability.

Validation/test JSONL сохранены в datasets, по 30 строк; labels из трёх routes,
`ambiguous`, `unsupported`. Examples в `routing.py` не включены в evaluation.
SHA-256 и grid search только validation зафиксированы в classification report.
Test v1 выполнен после выбора параметров; новые итерации помечать.

Macro-F1: среднее по 3 in-scope routes, abstention считается FN для истинного
route; ошибочные route predictions на OOS/ambiguous считаются FP. Дополнительно
5×5 confusion matrix (3 routes + clarify + unsupported), coverage = selected/N,
selective accuracy = correct_selected/selected (null при нуле selected).
Отдельно clarification rate, OOS rejection recall и false-route rate на OOS.
Не подменять semantic quality unit tests с искусственными scores.

## Workflow и состояние

`authenticate → validate_input → classify → clarify / unsupported / authorize`
`authorize → execute_handler → bounded_retry / error / validate_output`.

После `validate_output`: успешный PDF + включённый флаг → `generate_answer → response`;
остальные случаи → `response`. При `generation=unavailable` поиск остаётся успешным.

LangGraph state живёт во время invocation. Между HTTP запросами сохраняется
только clarification tuple (masked query, candidates, owner, deadline) в
ExpiringStore; не используется долговечный LangGraph checkpointer.
Это реальное краткоживущее состояние, но не crash recovery.
TTL 300 s, 128 записей, atomic consume. Sessions — 1800 s, 128 записей.
Lazy cleanup при следующей операции; restart всё удаляет. Один API worker.

## Timeouts и ошибки

Handler: 3 s/attempt; SQL connect 2 s, statement 2 s; максимум 2 попытки
с delay 100 ms. Retry только connectivity, query cancellation, serialization.
Auth/schema errors постоянные. HTTP orchestration budget — 15 s без генерации,
45 s при `ENABLE_GENERATION=1`. Ollama: одна попытка, общий deadline 30 s
на проверку модели и генерацию, до 320 output tokens и 32 KiB HTTP response
в JSON-режиме. SSE-режим ограничивает NDJSON Ollama 256 KiB с учётом
служебных полей, накопленный content — 32 KiB, answer — 1600 символами.
Возврат к исходным выдержкам не является повторной попыткой handler.
Python
не гарантирует остановку нативной CPU inference по asyncio timeout; нужен
отдельный замер/контроль на следующем этапе. Один concurrent query, остальные
получают busy; высокая пропускная способность не обещается.

Нет production endpoint для fault injection. Opt-in startup DEMO_MODE=1 +
DEMO_FAIL_COUNT=1/2 задаёт process-wide bounded искусственный сбой выбранного
route; реальный delegate используется после исчерпания счётчика.
Проверены оба случая через настоящие Jaeger traces.

## Security boundaries

500 символов query, 8 KiB body (включая streamed body), 5 результатов.
SQL statement constant, ID/role — параметры. SQL transaction read-only.
Output allowlist не содержит ACL/private notes. Email/RU phone regex masking
не распознаёт ФИО, адреса и все варианты PII. Текст/credentials/state не
логируются; default validation errors заменены безопасным status.
До demo нужно проверить реальные HTTP logs и все сторонние libraries.

Vector/Cypher contracts реализованы: ACL до LIMIT и финальный deny-by-default,
Cypher fixed depth 1, ID/role/limit parameters, без динамического query text.
Qdrant возвращает 5 ближайших разрешённых snippets с similarity score; отдельный
retrieval relevance threshold/reranker не калибровался. Это nearest-neighbor
retrieval, не гарантия применимости каждого snippet к оборудованию пользователя.
