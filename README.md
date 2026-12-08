# Secure Semantic Router

Учебный проект OTUS: защищённая семантическая маршрутизация запросов обслуживания
оборудования, без генеративной LLM. Три целевых маршрута: PostgreSQL tickets,
Qdrant instructions, Neo4j equipment regulations. Это не GraphRAG/multi-agent.

## Честный статус

**Локальный трёхмаршрутный MVP работает. Качество routing и конкурентность ограничены.**

- Написаны server-side sessions, deny-by-default, input/PII limits, score policy,
  local embedding adapter, LangGraph branching/clarification/retry, PostgreSQL
  handler и seed трёх заявок.
- Фактически прошли **38 тестов без skips**, включая настоящие модель,
  PostgreSQL/Qdrant/Neo4j, ACL, SQL/Cypher payloads и DB timeout.
- Поднят Uvicorn на loopback; отдельный HTTP-клиент получил карточку ТО-104.
  Простая web-страница открыта в browser, console errors при загрузке нет.
  Проверены негативный login и полный автоматизированный позитивный UI-прогон:
  три маршрута, ACL, clarification, retry trace и Grafana.
- Validation/test разделены. На test v1: Macro-F1 routes **0.741**,
  selective accuracy **92.3%**, coverage **43.3%**. Это baseline с существенными
  отказами на допустимые запросы, а не готовое промышленное качество.
- Есть `uv.lock`, локальная модель с hashes, все 6 ARM64 images с digests.
- Seed: 3 tickets, 12 synthetic instructions, 3 models, 12 graph edges.
  Работают Jaeger traces, защищённый Prometheus scrape и Grafana dashboard.
- 12 инструкций также оформлены в [PDF](datasets/instructions/README.md):
  файлы `datasets/instructions/pdf/DOC-001.pdf`–`DOC-012.pdf`.
  Это экспорт seed-корпуса; индексация по-прежнему берёт текст из `corpus.py`.
- Нагрузка C=1: SQL **38 RPS**, vector **13 RPS**, graph **46 RPS**, без ошибок.
  C=2: **95–97% busy/429**, не выдаём быстрые отказы за полезный throughput.
- Offline process-level check с запретом внешних Python sockets прошёл;
  полная изоляция macOS/VM не проверена.
- [Готовое видео](artifacts/video-v2/secure-router-demo.mp4): **6:32**, H.264/AAC,
  1280×900, 8.61 MiB. Автоматизированная запись реального стенда по главам,
  русская синтетическая озвучка; 9 сцен PASS, декодирование без ошибок.
  Видео — локальный git-ignored артефакт, передаётся отдельно от репозитория.

Тема согласована по сообщению автора; поэлементного исключения исходных критериев
нет. См. [применимость рубрики](docs/applicability.md).

## Проверенные команды

Из корня репозитория:

```bash
uv run --frozen ruff check src tests
RUN_LIVE_SQL=1 RUN_LIVE_FULL=1 uv run --frozen --env-file .env python -m unittest discover -s tests -v
```

Вторая команда требует подготовленных модели, seed и calibration artifacts.
Без live flags интеграционные тесты явно пропускаются. Отчёт:
[полный локальный стенд](docs/reports/system-v1.md).

## Запуск после подготовки окружения

Проверенные шаги и оставшиеся gates:
[macOS runbook](docs/runbooks/local-macos.md).
Инструменты, модель и все сервисы установлены с согласия владельца.
Runtime не скачивает модель автоматически и не имеет mock fallback.

`ENABLE_ROUTER=0` (default): только liveness, API query возвращает 503.
`ENABLE_ROUTER=1`: обязательны local model, credentials, DSN и пороги.
Threshold/margin v1 подобраны на validation до независимого test: 0.87 / 0.035.
`ALL_SOURCES=1` подключает все три handler; без него доступен SQL slice.

Проверенный запуск подготовленного стенда:

```bash
ENABLE_ROUTER=1 ALL_SOURCES=1 ENABLE_TELEMETRY=1 ROUTING_THRESHOLD=0.87 ROUTING_MARGIN=0.035 uv run --frozen --env-file .env uvicorn knowledge_platform.main:app --host 127.0.0.1 --port 8000 --workers 1 --no-access-log
```

UI: <http://127.0.0.1:8000>. Локальные passwords в `.env`, не в Git.
Диагностика владельца: Jaeger `:16686`, Prometheus `:9090`, Grafana `:3000`
(admin + локальный GRAFANA_PASSWORD). Это отдельные admin interfaces.

## Документы

- [Паспорт](docs/project.md), [требования](docs/requirements.md)
- [Архитектура и диаграммы](docs/architecture/overview.md), [ADR](docs/adr/README.md)
- [API, routing, authorization, workflow](docs/specs/router.md)
- [Traceability](docs/traceability.md)
- [Offline protocol](docs/runbooks/offline.md)
- [Classification baseline](docs/reports/classification-v1.md)
- [Security первого среза](docs/reports/security-slice.md)
- [Полные интеграционные проверки](docs/reports/system-v1.md), [нагрузка](docs/reports/load-v1.md)
- [Сценарий защиты и измерений](docs/demo.md)
- [Changelog](CHANGELOG.md)

Исторический [stage-1 report](docs/reports/stage-1-checks.md) относится к прежней
теме и не подтверждает текущий код. Все application sources находятся в `src/`,
инфраструктура — `infra/`, тесты — `tests/`. Корпоративных данных нет.
