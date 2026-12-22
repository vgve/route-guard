# Optional Ollama generation — 2026-12-15

> Исторический материал до SSE. Числа, кадры и результаты ниже сохранены как evidence
> прежней версии; потоковый черновик они не подтверждают. Текущая архитектура:
> [ADR-0008](../adr/0008-streaming-drafts.md), проверки: [streaming-v1](../reports/streaming-v1.md).

## Подготовленное окружение

- Ollama `0.40.21`, native macOS; Metal на Apple M4 Pro.
- `qwen3:1.7b`, GGUF Q4_K_M; Ollama сообщает parameter_size `2.0B`
  (название family/size label — 1.7B).
- Manifest digest:
  `8f68893c685c3ddff2aa3fffce2aa60a30bb2da65ca488b61fff134a4d1730e7`.
- Размер по `/api/tags`: 1 359 293 444 bytes.
- Файлы в `models/ollama`; модель загружена явно, runtime pull отсутствует.
- Loopback `127.0.0.1:11434`, `OLLAMA_NO_CLOUD=1`, concurrency=1, context=4096.
- Native API на `127.0.0.1:8000` с `ENABLE_GENERATION=1`.

Homebrew установил Ollama/MLX и Python 3.15.2, обновил dependencies
ca-certificates, openssl@4, readline, sqlite, xz, lz4, zstd.
`python3` Homebrew переключён на 3.15 (backup старых links создан Homebrew).
Приложение проверено на прежней `.venv` Python 3.12.16; uv.lock не менялся.
Автозапуск Ollama не включался. Подробнее: [runbook](../runbooks/ollama.md).

## Свежие проверки

Полный прогон:

```bash
RUN_LIVE_SQL=1 RUN_LIVE_FULL=1 RUN_LIVE_GENERATION=1 uv run --offline --no-sync --frozen --env-file .env python -m unittest discover -s tests -v
```

**52 PASS, 0 skipped, 16.043 s**. Ruff и `git diff --check` PASS.

Новые unit checks: генерация только после разрешённого успешного PDF retrieval;
отключённый флаг, unauthenticated, forbidden graph, SQL, not_found и невалидный
output не вызывают модель. В контекст не попадают посторонние поля/items.
HTTP errors, timeout, слишком большой/невалидный ответ, выдуманные ссылки,
tool_calls, thinking tags и token truncation дают fallback.
Digest mismatch не отправляет prompt.

Live integration tests используют настоящие encoder/Qdrant/Ollama:
ответ для operator с PDF citation, SQL без генерации; намеренно несовпадающий
expected digest оставляет разрешённые PDF results.
Исторический routing test v1 не использовался для настройки параметров.

Дополнительно:

- Настоящий HTTP login/query/logout: генерация по DOC-001.pdf, стр. 1.
- Chrome UI: видны текст ответа и ссылка на PDF-страницу; password input после
  login пустой; screenshot просмотрен.
- Jaeger: настоящий `generate_answer`, outcome `generation_ok`; текст ответа
  в trace JSON не найден.
- Ollama действительно остановлен, порт 11434 закрыт: запрос API вернул
  HTTP 200 / status=ok / generation=unavailable с прежними PDF items.
  Файлы модели и хранилища при этом не удалялись.
- После перезапуска Ollama генерация восстановилась без перезапуска API;
  защищённый `/metrics` содержит измерения узла `generate_answer`.

Evidence: `artifacts/ollama-v1/http.json`, `checks.json`, `ui.png`, `outage.json`,
`recovery.json`.
Секреты/токены в эти файлы не записывались.
Первый browser smoke остановился на CSP unsafe-eval в тестовом wait_for_function;
проверка повторена через locator assertions без изменения CSP приложения.

## Пример ответа и область проверки

Для «Как очистить фильтр?» модель перечислила отключение питания, снятие,
промывку водой, сушку и установку фильтра, сохранила оговорку о синтетическом
документе. Ссылка — DOC-001.pdf, страница 1; источник совпадает с retrieval.

Первый запрос через TestClient: 2.825 s, отдельный прогретый socket HTTP:
0.770 s. Это два одиночных smoke-измерения с разными условиями, **не latency
benchmark/SLO**. Ollama использует внутренний prompt/KV cache; измерения
не означают, что в приложении реализован result cache.

Проверены интеграция, границы доступа и fallback.
Следующий этап — generation quality, prompt-injection, load и offline проверки.
Старая video-v2/quality/load/offline evidence остаётся baseline без генерации.
Система не предоставляет LLM инструменты и не передаёт ей решение об ACL.
