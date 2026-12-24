# RouteGuard

**Local semantic routing with access control across SQL, vector, and graph data sources.**

Защищенный семантический маршрутизатор корпоративных запросов с отказоустойчивой оркестрацией в закрытом контуре.

RouteGuard направляет запросы на естественном языке к подходящему источнику данных
и возвращает структурированный результат. Локальный multilingual encoder
распознаёт намерение, LangGraph управляет выполнением, а серверные политики
контролируют доступ к маршрутам и данным.
Для PDF-поиска подключена локальная генеративная LLM **Qwen3 1.7B через Ollama**:
при `ENABLE_GENERATION=1` приложение дополняет выдержки кратким ответом со ссылкой
на страницу. Маршрутизация выполняется отдельным encoder, независимо от LLM.

Пример предметной области — обслуживание оборудования: статусы заявок,
поиск инструкций и связанные с моделями регламенты.

## Возможности

- **Три способа работы с данными.** Точное чтение заявок из PostgreSQL,
  семантический поиск в Qdrant и обход явных связей в Neo4j.
- **Контроль доступа на сервере.** Роли operator и engineer, deny-by-default,
  проверки прав на маршрут и отдельные записи.
- **Уточнение намерения.** При неоднозначном запросе пользователь выбирает
  маршрут; состояние уточнения привязано к сессии, имеет TTL и используется
  однократно.
- **Управляемое выполнение.** Условные переходы LangGraph, таймауты,
  ограниченные повторы read-only операций и контролируемые ошибки источников.
- **Наблюдаемость.** OpenTelemetry traces в Jaeger, защищённый endpoint метрик,
  Prometheus и готовая панель Grafana.
- **Локальный inference.** Модель загружается с диска; версии зависимостей,
  revision модели и digests контейнеров закреплены.
- **Browser UI.** Вход по роли, отправка запросов, уточнение маршрута
  и просмотр ответа с идентификаторами источников и trace ID.
- **Опциональная локальная LLM.** `ENABLE_GENERATION=1` добавляет краткий ответ
  Qwen3 1.7B через Ollama по лучшей разрешённой PDF-выдержке; при сбое доступны
  исходные результаты. По умолчанию генерация отключена.
  [Запуск Ollama](docs/runbooks/ollama.md).

## Как это работает

```mermaid
flowchart TD
    UI[Browser UI] --> API[FastAPI · Authentication]
    API --> Encoder[Local multilingual encoder]
    Encoder --> Router[LangGraph · Routing policy]
    Router --> Clarify[Clarification]
    Clarify --> ACL[Route authorization]
    Router --> ACL
    Router --> Unsupported[Unsupported response]
    ACL --> SQL[PostgreSQL · Tickets]
    ACL --> Vector[Qdrant · Instructions]
    ACL --> Graph[Neo4j · Regulations]
    SQL --> Result[Structured response]
    Vector --> Checked[Data ACL and output validation]
    Checked --> Generate{"PDF ok + ENABLE_GENERATION=1?"}
    Generate -->|Yes| Ollama[Local Ollama · Qwen3 1.7B]
    Generate -->|No| Result
    Ollama -->|NDJSON answer fragments| Draft[Unverified draft via SSE]
    Draft --> UI
    Ollama -->|Final validation or fallback| Result
    Result -->|SSE done or legacy JSON| UI
    Graph --> Result
```

| Маршрут | Источник | Пример запроса | Ответ |
| --- | --- | --- | --- |
| `ticket_status` | PostgreSQL | «Какой статус заявки ТО-104?» | Карточка заявки |
| `instruction_search` | Qdrant; optional Ollama | «Как очистить фильтр?» | PDF-выдержки, страницы, similarity; при включённой LLM — ответ с citation |
| `equipment_regulations` | Neo4j | «Какие регламенты относятся к модели X?» | Документы и пути связей с оборудованием |

Маршрутизация использует cosine similarity по примерам намерений.
Параметры выбора маршрута определены на validation-наборе.
Права проверяются независимо от решения классификатора, в том числе
после выбора пользователем варианта уточнения.

## Стек

| Слой | Технологии |
| --- | --- |
| API и workflow | Python 3.12, FastAPI, LangGraph |
| Embeddings | `intfloat/multilingual-e5-small`, CPU |
| Генеративный ответ по PDF | Ollama, `qwen3:1.7b` Q4_K_M, Metal; pinned model digest |
| Хранилища | PostgreSQL, Qdrant, Neo4j |
| Наблюдаемость | OpenTelemetry, Jaeger, Prometheus, Grafana |
| Окружение | uv, Docker Compose; macOS + Colima |
| Проверки и демо | pytest, unittest, Node.js, Ruff, Playwright, FFmpeg |

## Запуск

Пошаговая подготовка Python-окружения, локальной модели, credentials,
контейнеров и seed описана в [руководстве по запуску](docs/runbooks/local-macos.md).

Для режима, показанного в актуальном видео, подготовьте и запустите
[Ollama с локальной моделью](docs/runbooks/ollama.md), затем выполните:

```bash
DOCKER_CONTEXT=colima-secure-router docker-compose --env-file .env -f infra/compose.yaml --progress quiet up -d --pull never
uv run --frozen --env-file .env python -m knowledge_platform.ready
ENABLE_GENERATION=1 ENABLE_ROUTER=1 ALL_SOURCES=1 ENABLE_TELEMETRY=1 ROUTING_THRESHOLD=0.87 ROUTING_MARGIN=0.035 uv run --frozen --env-file .env uvicorn knowledge_platform.main:app --host 127.0.0.1 --port 8000 --workers 1 --no-access-log
```

Для режима только с результатами поиска задайте `ENABLE_GENERATION=0`.
Без этого флага генерация также отключена. `/api/info` показывает активный режим.

| Интерфейс | Адрес |
| --- | --- |
| Приложение | <http://127.0.0.1:8000> |
| API docs | <http://127.0.0.1:8000/docs> |
| Jaeger | <http://127.0.0.1:16686> |
| Prometheus | <http://127.0.0.1:9090> |
| Grafana | <http://127.0.0.1:3000/d/secure-router> |

Пароли и параметры подключения задаются в локальном `.env`.
Секреты, runtime-данные и файлы модели исключены из Git.

## Тестирование

**Исторический live-прогон: 52 теста пройдены** (2026-12-15), включая PDF ingestion, локальную Ollama и интеграционные проверки с encoder
и всеми тремя источниками данных. Проверяются ACL, SQL/Cypher injection payloads,
таймауты, уточнение намерения и ограниченные повторы.

```bash
uv run --frozen ruff check src tests
RUN_LIVE_SQL=1 RUN_LIVE_FULL=1 RUN_LIVE_GENERATION=1 uv run --frozen --group pdf --env-file .env python -m unittest discover -s tests -v
```

Полный прогон требует подготовленных encoder, Ollama/Qwen3, PDF-индекса, seed
и calibration artifacts. Без `RUN_LIVE_GENERATION=1` два Ollama integration tests пропускаются.
Методика и результаты доступны в отчётах:
[интеграционные проверки](docs/reports/system-v1.md),
[качество маршрутизации](docs/reports/classification-v1.md),
[нагрузка](docs/reports/load-v1.md).
Результат перехода на PDF: [проверки PDF-поиска](docs/reports/pdf-search-v1.md).
Результат добавления LLM: [проверки Ollama](docs/reports/generation-v1.md).

## Демонстрационные данные

Воспроизводимый синтетический набор содержит 3 заявки, 12 инструкций,
3 модели оборудования и 12 связей `HAS_REGULATION`.
Инструкции также доступны в [PDF](datasets/instructions/README.md);
поиск индексирует текст, извлечённый из этих PDF, с номером страницы и SHA-256.
Перед первым запуском обновлённого API выполните
`uv run --frozen --group pdf --env-file .env python -m knowledge_platform.ingest_pdf`.
Новая коллекция `instructions_pdf_v1` не изменяет старую `instructions_v1`.
Порядок индексации описан в [руководстве](docs/runbooks/pdf-search.md).

[Обучающее видео и пояснения](docs/delivery/README.md): 10:39, без звука.
Показаны поиск заявки, потоковый черновик и итог по PDF, отказ operator в доступе
к регламентам, вход engineer и недоступность модели с сохранением PDF-выдержек.
Во всех пяти кейсах раскрыты источники либо объяснено их отсутствие,
а JSON просмотрен до конца. Замедления и сокращение ожидания подписаны.
[Руководство по записи](docs/runbooks/record-educational-demo.md).

## Структура проекта

```text
src/knowledge_platform/  API, routing, handlers, UI и CLI-инструменты
infra/                  Docker Compose и конфигурация observability
tests/                  Unit- и интеграционные тесты
datasets/               Validation/test-наборы и PDF-инструкции
docs/                   Архитектура, спецификации, ADR и отчёты
```

## Документация

- [Шпаргалка для защиты и ответы на вопросы комиссии](docs/delivery/defense-faq.md)
- [Материалы защиты: презентация, видео без звука и текст выступления](docs/delivery/README.md)
- [Архитектура и диаграммы](docs/architecture/overview.md)
- [Архитектурные решения](docs/adr/README.md)
- [API, маршрутизация и авторизация](docs/specs/router.md)
- [Локальное окружение](docs/runbooks/local-macos.md)
- [Ollama: настройка и запуск](docs/runbooks/ollama.md)
- [Ollama: архитектурное решение](docs/adr/0007-optional-local-generation.md)
- [Ollama: фактические проверки](docs/reports/generation-v1.md)
- [Проверка offline-режима](docs/runbooks/offline.md)
- [История изменений](CHANGELOG.md)

## Лицензия

[MIT](LICENSE)

## Streaming: текущий UI

POST `/api/query` + `Accept: text/event-stream` возвращает sources → delta → done.
UI помечает текст как непроверенный черновик, заменяет его после проверки или удаляет
при отказе/обрыве, сохраняя полученные выдержки. JSON API без Accept сохранён.
Новый запрос и выход отменяют поток. SSE бизнес-ошибки находятся в done.status,
а не в HTTP-коде уже открытого потока. Подробности: [контракт](docs/specs/router.md),
[архитектурное решение](docs/adr/0008-streaming-drafts.md),
[проверки](docs/reports/streaming-v1.md).

```bash
uv run --frozen --group pdf python -m pytest tests -q
node --test tests/test_streaming_ui.cjs
```

[Проверки потока](docs/reports/streaming-v1.md) и [результаты в браузере](docs/reports/video-educational.md).
