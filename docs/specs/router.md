# Контракт первого среза и последующих расширений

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
`GET /api/info` сообщает только demo_mode, без секретов.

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
`authorize → execute_handler → bounded_retry / error / validate_output → response`.

LangGraph state живёт во время invocation. Между HTTP запросами сохраняется
только clarification tuple (masked query, candidates, owner, deadline) в
ExpiringStore; не используется долговечный LangGraph checkpointer.
Это реальное краткоживущее состояние, но не crash recovery.
TTL 300 s, 128 записей, atomic consume. Sessions — 1800 s, 128 записей.
Lazy cleanup при следующей операции; restart всё удаляет. Один API worker.

## Timeouts и ошибки

Handler: 3 s/attempt; SQL connect 2 s, statement 2 s; максимум 2 попытки
с delay 100 ms. Retry только connectivity, query cancellation, serialization.
Auth/schema errors постоянные. HTTP orchestration budget 15 s, однако Python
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
