# macOS runbook — локальный трёхмаршрутный MVP

## Окружение 2026-12-08

macOS 15.7.1 / Apple M4 Pro, 14 logical cores / 24 GiB. После согласия владельца установлены uv 0.13.13,
Colima 0.10.3, Docker CLI 29.10.1, standalone docker-compose 5.8.1,
Python 3.12.16 и `.venv` из `uv.lock`. Системный Python 3.14.7 не заменён.

Colima profile `secure-router`: 4 CPU / 8 GiB / virtual disk budget 40 GiB.
Подняты PostgreSQL, Qdrant, Neo4j, Jaeger, Prometheus и Grafana.
Homebrew при первой установке автоматически сделал update/cleanup старого кэша;
для будущих установок учитывать эти побочные действия.

## Повторная подготовка на чистой машине

Установки/крупные загрузки требуют разрешения. Это уже выполненные команды:

```bash
brew install uv colima docker docker-compose
uv python install 3.12
uv sync --frozen --python 3.12
colima start --profile secure-router --cpu 4 --memory 8 --disk 40
```

Для текущего checkout `uv.lock` уже есть: не выполнять новый `uv lock` без
причины обновить версии. `uv lock --check` проверяет согласованность.
Новый Colima profile автоматически стал текущим Docker context. Все команды
ниже задают context явно. Не переинициализировать существующие profiles.
Используем `docker-compose` binary: изменение пользовательского Docker config
для plugin discovery не потребовалось.

## Конфигурация и модель

Выполнено один раз:

```bash
uv run --frozen python -m knowledge_platform.prepare config
uv run --frozen python -m knowledge_platform.prepare model
```

`config` создаёт `.env` mode 0600 с random passwords и DSN, не выводит их
и отказывается перезаписывать существующий файл. Для входа в browser владелец
сам смотрит OPERATOR_PASSWORD/ENGINEER_PASSWORD локально; не вставлять их в отчёты.
`.env` исключён из Git.

`model` скачивает только 10 нужных файлов (~493 MB) pinned revision
`614241f622f53c4eeff9890bdc4f31cfecc418b3` и сохраняет SHA-256 manifest.
Не запускается автоматически при API startup. MIT заявлен model card;
отдельного LICENSE файла в проверенном tree нет. Русский язык и 384-dimensional
encoder подтверждены metadata; CPU inference на этом компьютере выполнен.
Snapshot в `models/multilingual-e5-small`, вне Git.

Первоначальная оценка загрузки инструментов/VM/Python/deps/model/PostgreSQL:
1.7–4.3 GB; это оценка, не измерение общего сетевого трафика.
Резерв диска для полного будущего стенда с cache/VM: 15–25 GB.

## PostgreSQL

Проверены manifest `postgres:17-bookworm` → linux/arm64/v8 и immutable digest
`sha256:f3f92abad8b8105cb7e2bb5d76433640025be3221ce9758ba0ebcf0e115a73a9`.
Compose использует именно этот digest. Не объявляется последним/security-audited.

```bash
DOCKER_CONTEXT=colima-secure-router docker-compose --env-file .env -f infra/compose.yaml config --quiet
DOCKER_CONTEXT=colima-secure-router docker-compose --env-file .env -f infra/compose.yaml up -d --wait postgres
uv run --frozen --env-file .env python -m knowledge_platform.seed
```

Seed create-if-not-exists/insert-on-conflict-do-nothing, без удаления и перезаписи.
Порт `127.0.0.1:5432`. Не выводить полную Compose config (содержит credentials).
Изменение `.env` пароля не меняет пароль в существующем volume автоматически.

## Calibration и проверки

Validation/test команды выполнены один раз:

```bash
uv run --frozen --env-file .env python -m knowledge_platform.evaluate calibrate --model-path models/multilingual-e5-small --output artifacts/validation-v1.json
uv run --frozen --env-file .env python -m knowledge_platform.evaluate test --model-path models/multilingual-e5-small --output artifacts/test-v1.json
```

Файлы создаются exclusively. Не перезаписывать историю ради повторного запуска;
задавать новые `--parameters`/`--output`. Test не использовать для tuning.
Параметры v1: threshold=.87, margin=.035. Результаты и методика:
[baseline report](../reports/classification-v1.md).

```bash
uv run --frozen ruff check src tests
RUN_LIVE_SQL=1 uv run --frozen --env-file .env python -m unittest discover -s tests -v
```

На SQL-этапе получено 29 PASS; текущая полная команда с RUN_LIVE_FULL и
38 тестами приведена ниже в разделе подготовки остальных сервисов.
Live tests временно блокируют `tickets` для проверки statement timeout;
запускать без параллельного пользовательского демо.

## Запуск API и UI

Запуск в retrieval-only режиме (генерация отключена):

```bash
ENABLE_ROUTER=1 ALL_SOURCES=1 ENABLE_TELEMETRY=1 ROUTING_THRESHOLD=0.87 ROUTING_MARGIN=0.035 uv run --frozen --env-file .env uvicorn knowledge_platform.main:app --host 127.0.0.1 --port 8000 --workers 1 --no-access-log
```

Для текущего демо с LLM сначала запустите
[локальную Ollama/Qwen3](ollama.md), затем добавьте к этой команде
`ENABLE_GENERATION=1`. Режим отображается в UI и `/api/info`.

Открыть <http://127.0.0.1:8000>. Browser load проверен. Пользователь выбирает
operator/engineer и вводит свой локальный пароль. Token хранится только в RAM
страницы; reload потребует login. OpenAPI: `/docs` (не основной UI).

`/health/live` — liveness, не readiness. Прямой socket HTTP login/query/logout
проверен: ТО-104 → 200 с PostgreSQL source. Все handlers работают при ALL_SOURCES=1;
operator graph → 403. Trace ID связывает ответ с Jaeger; для admin открыть
`http://127.0.0.1:16686/trace/<trace_id>`.
Native env `HF_HUB_OFFLINE=1` запрещает model Hub download, но полного
отключения внешней сети ещё не проверяли. LangSmith cloud tracing отключается
кодом runtime независимо от inherited flags.

## Остановка

API: Ctrl+C в терминале запуска. Не удалять volumes.

```bash
DOCKER_CONTEXT=colima-secure-router docker-compose --env-file .env -f infra/compose.yaml stop
colima stop --profile secure-router
```

## Подготовка остальных сервисов (уже выполнено)

Все ARM64 manifests/digests перечислены в [system report](../reports/system-v1.md).
Из корня проекта, после создания `.env` и загрузки модели:

```bash
uv sync --frozen
uv run --frozen --env-file .env python -m knowledge_platform.prepare services
DOCKER_CONTEXT=colima-secure-router docker-compose --env-file .env -f infra/compose.yaml --progress quiet up -d
uv run --frozen --env-file .env python -m knowledge_platform.ready
ALL_SOURCES=1 uv run --frozen --group pdf --env-file .env python -m knowledge_platform.seed
RUN_LIVE_SQL=1 RUN_LIVE_FULL=1 uv run --frozen --group pdf --env-file .env python -m unittest discover -s tests -v
```

`services` добавляет missing random secrets и metrics-token file, не печатает
значения. Запускать с `--env-file .env`; пустые вручную заданные secrets нужно
заполнить, они не заменяются молча. Prometheus token file лежит в `data/secrets/`
(host directory 0700, файл 0644 для UID контейнера; в Git не попадает).
После ручной смены METRICS_TOKEN синхронизировать этот локальный файл с новым
значением; автоматического secret rotation нет.

`ready` ограничен 65 s и проверяет SELECT 1, Qdrant collections и Neo4j RETURN 1.
Running container не является readiness. Повторный seed проверен; не использовать
`down -v`, delete collection или DETACH DELETE для переинициализации.

Grafana: <http://127.0.0.1:3000/d/secure-router>, пользователь admin, пароль
GRAFANA_PASSWORD из `.env`. Prometheus scrape на `host.lima.internal:8000` —
проверенный маршрут Colima→native loopback, внешний LAN listener не нужен.
Для другой VM-системы этот hostname нужно проверить отдельно.

Дополнительные выполненные проверки:

```bash
uv run --frozen --env-file .env python -m knowledge_platform.verify_observability
uv run --frozen --env-file .env python -m knowledge_platform.offline_check
uv run --frozen --env-file .env python -m knowledge_platform.benchmark --duration 30 --concurrency 1 2 --output artifacts/load-v1.json
```

Evidence-файлы создаются exclusively. Перед повтором сохранить историю или
для benchmark выбрать новый output. Offline guard не заменяет host firewall.

## Demo fault injection

На отдельном demo process (например port 8001, чтобы не останавливать обычный):

```bash
DEMO_MODE=1 DEMO_FAIL_COUNT=1 DEMO_FAIL_ROUTE=ticket_status ENABLE_ROUTER=1 ALL_SOURCES=1 ENABLE_TELEMETRY=1 ROUTING_THRESHOLD=0.87 ROUTING_MARGIN=0.035 uv run --frozen --env-file .env uvicorn knowledge_platform.main:app --host 127.0.0.1 --port 8001 --workers 1 --no-access-log
```

Первый **разрешённый** ticket query получает искусственный transient на первой
попытке и настоящий PostgreSQL result на второй. COUNT=2 демонстрирует исчерпание
двух попыток. Budget process-wide, расходуется один раз; subsequent requests
работают нормально. UI показывает DEMO MODE. Без DEMO_MODE startup с count>0
отклоняется. Публичного mutation endpoint для fault injection нет.
Prometheus scrape настроен на основной 8000; demo 8001 trace экспортируется в тот же Jaeger.

## Актуальность потокового режима

Текущий UI получает SSE: sources, delta (непроверенный черновик), done.
При отказе финальной проверки или обрыве черновик удаляется. JSON-клиенты
сохраняют прежний контракт; HTTP 403/429 в открытом SSE заменены статусами
forbidden/busy внутри done при HTTP 200. Автоматического reconnect нет.
Для повторной демонстрации добавить показ пометки черновика, финализации,
отказа и отмены; старые видео и offline/load evidence не подтверждают SSE.
Подробный сценарий проверки: [Ollama](ollama.md).
