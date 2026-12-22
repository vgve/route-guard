# Локальный ответ по PDF: Ollama

## Окружение

Ollama установлен через Homebrew без auto-update/cleanup. Команда установки
также обновила семь Homebrew dependencies и установила Python 3.15/MLX.
Homebrew переключил `/opt/homebrew/bin/python3` на 3.15; прежние links
сохранены Homebrew в `~/Library/Caches/Homebrew/Backup`.
Python проекта остаётся `.venv` / uv Python 3.12.16.
Автозапуск через `brew services` не включён.

Модель: `qwen3:1.7b`, Q4_K_M, примерно 1.4 GB,
[официальная карточка](https://ollama.com/library/qwen3:1.7b).
Модельные файлы находятся в `models/ollama` (git-ignored).
Проверенная версия Ollama: `0.40.21`. Digest модели закреплён в `generation.py`:
`8f68893c685c3ddff2aa3fffce2aa60a30bb2da65ca488b61fff134a4d1730e7`.
Перед отправкой контекста приложение проверяет `/api/tags`; отсутствующий или
другой digest даёт fallback без запроса генерации. Тег может измениться upstream:
не обновлять pinned digest без повторной проверки модели.
Новых Python dependencies для генерации нет: используется уже имеющийся httpx.

## Запуск

В отдельном терминале, если порт 11434 свободен:

```bash
OLLAMA_HOST=127.0.0.1:11434 OLLAMA_MODELS="$PWD/models/ollama" OLLAMA_NO_CLOUD=1 OLLAMA_NOPRUNE=1 OLLAMA_NUM_PARALLEL=1 OLLAMA_MAX_LOADED_MODELS=1 OLLAMA_MAX_QUEUE=1 OLLAMA_CONTEXT_LENGTH=4096 OLLAMA_FLASH_ATTENTION=1 ollama serve
```

Для подготовленного стенда повторная загрузка не нужна. На новой машине
после согласования установки и загрузки:

```bash
OLLAMA_HOST=127.0.0.1:11434 ollama pull qwen3:1.7b
```

API (остановить прежний экземпляр перед запуском на том же порту):

```bash
ENABLE_GENERATION=1 ENABLE_ROUTER=1 ALL_SOURCES=1 ENABLE_TELEMETRY=1 ROUTING_THRESHOLD=0.87 ROUTING_MARGIN=0.035 uv run --frozen --env-file .env uvicorn knowledge_platform.main:app --host 127.0.0.1 --port 8000 --workers 1 --no-access-log
```

Открыть UI и спросить «Как очистить фильтр?». Видны ответ по PDF, ссылка
на страницу и исходные retrieval items. SQL/graph не передаются в Ollama.
Для исходного режима перезапустить API без `ENABLE_GENERATION=1`.
Сеть не используется для автоматического pull; отсутствующая модель даёт fallback.
Ollama слушает loopback без пользовательской аутентификации: локальный владелец
машины доверенный, прямой Ollama API не является публичным интерфейсом приложения.

## Контракты и наблюдаемость

`/api/info` сообщает `generation_enabled`.
В успешном PDF response появляется объект `generation`:

- `status`: `ok`, `unavailable` или `insufficient_context`;
- `model`: `qwen3:1.7b`;
- при `ok`: `text` и `citations` с PDF provenance от сервера.

При проблеме генерации верхний `status=ok` и разрешённые `items` сохраняются.
HTTP request limit: 45 s при включённом флаге, 15 s без него.
Generation limit: 30 s, одна попытка. Во время генерации второй JSON query получает HTTP 429; SSE — done.status=busy.
Jaeger: узел `generate_answer`, outcome `generation_<status>`;
Prometheus: `router_node_seconds{node="generate_answer"}`.
Prompt/response и PDF body не добавляются в traces/logs.
UI не показывает поле thinking; режим reasoning отключён в запросе.

## Остановка и дальнейшая верификация

Ctrl+C в терминале Ollama; данные модели сохраняются. API останется способен
возвращать выдержки. Не удалять файлы модели/коллекции для отключения генерации.
`OLLAMA_NO_CLOUD=1` не заменяет проверку host/VM isolation.
Качество ответа, устойчивость к prompt injection и latency требуют отдельных
измерений; результаты baseline без генерации не переносятся на этот режим.
Детали решения: [ADR-0007](../adr/0007-optional-local-generation.md).

Полный набор, включая настоящую генерацию (требует подготовленной Ollama):

```bash
RUN_LIVE_SQL=1 RUN_LIVE_FULL=1 RUN_LIVE_GENERATION=1 uv run --frozen --group pdf --env-file .env python -m unittest discover -s tests -v
```

Фактические результаты: [generation-v1](../reports/generation-v1.md).

## Проверка SSE после обновления

Открыть UI с ENABLE_GENERATION=1 и отправить PDF-запрос. В Network проверить
Accept: text/event-stream и события sources, delta, done. Выдержки появляются
до ответа; черновик помечен непроверенным; после done появляется финальный текст
и server citations либо сообщение об отказе с исходными выдержками.

При выключенной/недоступной Ollama остаются sources и done с generation unavailable.
Закрыть вкладку во время генерации; проверить освобождение query lock новым запросом.
Остановку вычислений Ollama проверять отдельно: закрытие HTTP не доказывает её.
Повторить SQL, graph, clarification и отказ доступа: delta отсутствует.
Без Accept проверить прежний JSON-контракт. Для автоматических проверок:

```bash
uv run --frozen --group pdf python -m pytest tests -q
node --test tests/test_streaming_ui.cjs
```

Node tests используют DOM doubles; live flags в старых тестах проверяют JSON,
поэтому не заменяют описанный ручной SSE smoke. Фиксировать TTFT отдельно от
полного времени и не сравнивать его напрямую с историческим load-v1.
