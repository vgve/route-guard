# Router stage 1: inventory, gap analysis, checks

Дата: 2026-12-08. Статус: **SQL E2E PASS; полный MVP в разработке**.

**Исторический отчёт первого среза.** Текущее состояние трёхмаршрутного MVP
описано в [system-v1](system-v1.md); ограничения ниже относятся к этому этапу.

## Итог после разрешённой подготовки

- Пользователь разрешил инструменты, Python runtime, модель и PostgreSQL.
- Установлены uv 0.13.13, Colima 0.10.3, Docker CLI 29.10.1,
  docker-compose 5.8.1; Python 3.12.16; resolver создал uv.lock (105 packages).
  Runtime: FastAPI 0.165.2, LangGraph 1.2.25, sentence-transformers 5.7.0,
  torch 2.15.0, psycopg 3.3.10. Версии не объявляются security-audited.
- Отдельный profile `secure-router`: 4 CPU, 8 GiB, disk budget 40 GiB.
  Homebrew автоматически обновился и очистил устаревшие системные пакеты/кэш
  (ca-certificates/xz/bootsnap); явных команд удаления данных проекта не было.
  Colima автоматически сделал новый Docker context текущим.
- PostgreSQL ARM64 manifest проверен и закреплён в Compose. `up -d --wait postgres`
  завершился Healthy; seed трёх заявок выполнен.
- Модель скачана, 10 файлов хэшированы; local CPU inference успешно.
- Calibration validation → сохранённые параметры → независимый test v1.
  Результаты/ограничения в [classification](classification-v1.md).
- `RUN_LIVE_SQL=1 uv run --frozen --env-file .env python -m unittest discover -s tests -v`:
  **29 PASS, 0 skipped, 10.298 s**. Шесть тестов — реальный PostgreSQL и encoder.
  TestClient использует in-process HTTP transport; отдельный httpx client
  к Uvicorn `127.0.0.1:8000` также получил HTTP 200 / ticket_status / ТО-104.
- `ruff check src tests`, `uv lock --check`, Compose `config --quiet`: PASS.
  Проверка локальных Markdown links: PASS.
- Browser загрузил страницу, формы доступны, console errors = 0.
  Полный интерактивный login/query в browser не проверялся.
- `docker stats --no-stream`: PostgreSQL **27.05 MiB / 768 MiB**, CPU 0.49%
  в момент замера. Это idle snapshot, не нагрузочный отчёт.

Далее приведён **хронологический initial inventory до установки**. Его skipped
результаты и недоступность runtime заменены итогом выше, а не текущие блокеры.

## Исходное состояние

Рабочий каталог `/Users/grinberg.viktoriya/secure-knowledge-platform`.
`git status --short --branch`: `No commits yet on main`, существующие файлы
untracked. Локальных `AGENTS*.md` не найдено. Соседний проект не исследовался.
Не выполнялись commit/push/reset, удаление данных, переинициализация или установки.

Каркас: один `/health/live`, три Compose services, документы старой retrieval
темы. Нет authorization, classifier, workflow, storage adapters, tests, lockfile.
ADR-0001/0002 были Proposed, ADR-0003 — Accepted for prototype.

## Gap → действие

| Gap | Результат этой итерации |
| --- | --- |
| Старый scope: OCR/Graph retrieval | Новый passport/requirements/applicability; ADR history сохранена |
| Только C4 L1/L2 | Target L1–L4, deployment, три sequence, ER, graph |
| Нет secure query path | Написан первый SQL slice с identity/routing/clarify/retry |
| Нет доступных dependencies | Unit core стандартной библиотекой; installs вынесены на согласование |
| Нет evidence | Этот отчёт отделяет PASS/skipped/pending |

## Фактически запущено

1. Inventory/read-only Git и поиск инструкций.
2. `command -v`: python3 и brew найдены, uv/docker/colima нет.
3. `python3 --version`: 3.14.7; `uname -m`: arm64;
   `sysctl -n hw.memsize`: 25769803776.
4. `importlib.util.find_spec`: fastapi/langgraph/sentence_transformers/pytest отсутствуют.
5. `PYTHONPATH=src python3 -m unittest discover -s tests -v`:
   **18 discovered, 14 PASS, 4 skipped, 0 failures**.
   Skipped: 1 HTTP test и 3 LangGraph tests; не считать их успешными.
6. AST parse: 10 Python files; `tomllib` parse pyproject — PASS.
7. HTTP metadata/model tree: зафиксированы revision, MIT metadata, file sizes.
   Веса не скачивались.

Security PASS относится только к local core: invalid credentials, token logout,
deny-by-default, malformed ACL, TTL/owner/replay/capacity, query limits, узкое
PII masking, закрытая ticket projection. Scores тестовые, handler fakes только
в ещё не запущенных unit workflow tests.

## Не выполнено на момент initial inventory

FastAPI smoke, LangGraph runtime, реальный PostgreSQL и SQL injection через
driver, CPU encoder inference, Compose config, ARM64 manifests, seed,
classifier metrics, нагрузка, offline, renderer Mermaid, browser UI.
Нет отдельного отчёта с придуманными Macro-F1/RPS/latency.

## Ограничения реализации на этапе SQL-среза

Два handlers отвечают 501; нет observability/trace ID и demo fault injection.
UI и evaluation datasets добавлены; SQL E2E проверен.
Single-worker in-memory state и conservative concurrency=1.
Нет durable recovery; CPU inference timeout не является принудительным kill.
Secrets из environment, owner-local trust, без SSO. Qdrant исходного Compose
пока без API key, поэтому стенд ещё не объявляется готовым security MVP.

Инструкции backend skill ссылаются на корпоративные patterns вне этого проекта.
Они не читались: пользователь явно ограничил работу отдельным учебным
репозиторием. Применены требования пользователя и локальные файлы; соответствие
непрочитанным корпоративным patterns не заявляется.

Следующий gate: остальные handlers и seed; разрешение на их images, затем
observability, измерения и полное offline-доказательство.
