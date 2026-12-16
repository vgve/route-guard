# PDF search — 2026-12-15

## Изменение

`instruction_search` использует `instructions_pdf_v1` вместо `instructions_v1`.
Текст извлекается pypdf из 12 существующих PDF, без чтения текста из corpus.py.
ID/ACL/version берутся из доверенного manifest; SHA-256 сверяется до индексации.
В ответ добавлены имя PDF, страница, хеш и детерминированный chunk ID.
Старая коллекция сохранена. SQL/Neo4j seed повторно не запускался.
Новых зависимостей/моделей не устанавливали и не скачивали.

## Свежие проверки

- До изменений Git: чистая `main`, tracking `origin/main`; AGENTS.md не найден.
- Colima и шесть контейнеров работали; основной API был остановлен.
- `ready`: PostgreSQL, Qdrant, Neo4j READY.
- `ingest_pdf`: 12 чанков, 12 вставлены; повтор: 12 чанков, 0 вставлены.
- Полный unittest: **43 PASS, 0 skipped, 13.797 s** с реальными моделью и БД.
- Новые unit tests: текст только из PDF при пустом corpus, две страницы,
  стабильные ID, перекрывающиеся чанки, проверка SHA-256, path traversal,
  пустая/неизвестная ACL, страница без текста.
- Live vector: запрос «Как очистить фильтр?» → DOC-001, `format=pdf`,
  `file=DOC-001.pdf`, `page=1`.
- Live ACL: exact private PDF vector не раскрывает DOC-004/закрытый sentinel
  оператору; пять разрешённых результатов после фильтрации до top-k.
- Ruff PASS; `uv lock --check --offline` PASS.
- Обновлённый API запущен на `127.0.0.1:8000`; socket HTTP smoke:
  liveness 200, login operator, поиск → DOC-001.pdf / страница 1 / SHA-256, logout.
  `git diff --check` PASS.

Использованы уже установленные зависимости без sync/download:

```bash
uv run --offline --no-sync --frozen --env-file .env python -m knowledge_platform.ingest_pdf
RUN_LIVE_SQL=1 RUN_LIVE_FULL=1 uv run --offline --no-sync --frozen --env-file .env python -m unittest discover -s tests -v
.venv/bin/ruff check src tests
uv lock --check --offline
```

## Область применения

Это ingestion локальных доверенных текстовых PDF с администраторским manifest.
OCR, HTTP upload/download и автоматическая PDF→Neo4j extraction не реализованы.
У шаблонных PDF индексируется текст инструкции, без служебной шапки/disclaimer.
Параметры маршрутизации и test v1 не менялись.
Новые quality/load/offline benchmarks и перезапись видео не выполнялись.
Прежнее видео 6:32 сохранено; полное ручное прослушивание не выполнялось.
