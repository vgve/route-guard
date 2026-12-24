# Changelog

## Читаемые результаты и обновлённое видео

- Выдержки и результаты поиска отображаются обычным текстом; JSON и trace ID скрыты в раскрываемых технических подробностях.
- При недоступном ответе модели найденные фрагменты остаются видимыми с указанием документа и страницы.
- Видео перезаписано: реальный поток показан с подписанным замедлением ×12, отказ модели объяснён отдельно. Текст и таймкоды обновлены.


Значимые изменения проекта. Даты релизов добавляются после проверки соответствующего этапа.

## [Unreleased]

### Documentation — актуальный комплект защиты (2026-12-24)
- Основным демонстрационным материалом стало обучающее видео 10:39 с пятью кейсами.
- Удалены старый `routeguard-demo-silent.mp4` и сопроводительный `speech-video.md`.
- Обновлены ссылки в README и документации, а также манифест комплекта защиты.

### Documentation — current LLM mode (2026-12-16)
- Ollama отражена в вводном описании, стеке, README/C4 dataflow и команде запуска демо.
- API contract обновлён: generation, citations, флаг и таймауты 15/45/30 секунд.
- Старые ADR явно отмечены как история; актуальный FAQ описывает обе модели.
- Baseline-отчёты отделены от проверок генеративного режима.

### Added — PDF retrieval and optional local generation (2026-12-15)
- Индексация текста из PDF в отдельную коллекцию Qdrant; page/hash provenance,
  trusted manifest ACL, повторный запуск без перезаписи старого индекса.
- Опциональная native Ollama/Qwen3 1.7B с pinned digest: ответ по разрешённой
  выдержке, ограниченный deadline, fallback к исходным результатам.
- 52 tests PASS, browser answer/citation, Jaeger generation span и настоящая
  остановка/восстановление Ollama.
- Презентация защиты в PPTX/PDF по шаблону OTUS и отдельные тексты выступления.
- Recorder поддерживает немое видео и настоящую SIGSTOP/SIGCONT outage-сцену.
- Комплект защиты в docs/delivery: PPTX/PDF, MP4 6:40 без аудиопотока,
  отдельные тексты выступления; 10 сцен PASS, полное FFmpeg-декодирование PASS.

### Added — recorded browser demo
- Реальный browser rehearsal и запись 9 сцен PASS.
- MP4 6:32 с синтетической русской озвучкой: artifacts/video-v2/secure-router-demo.mp4.
- Проверены video/audio streams и полное декодирование FFmpeg без ошибок.
- Просмотрены контрольные кадры девяти глав; открытых credentials в них нет,
  18 текстовых артефактов проверены на совпадения с секретами окружения.
- Актуализированы README, demo/runbook, full-system report и traceability.

### Added — synthetic PDF instructions
- 12 одностраничных PDF в datasets/instructions/pdf с ID, моделью, версией,
  доступом и точным текстом канонического seed-корпуса.
- Export CLI с embedded Cyrillic font, стабильными metadata, SHA-256 manifest
  и защитой от перезаписи изменённых файлов; optional dependency group pdf.
- Проверены русский text roundtrip всех 12 PDF и побайтовая повторяемость экспорта.
- PDF ingestion/OCR и публичная раздача закрытых документов не добавлены.

### Added — three-source MVP (2026-12-08)
- Qdrant/Neo4j read-only handlers с pre-filter ACL и финальной проверкой выдачи.
- 12 synthetic instruction chunks, 3 equipment models и 12 явных graph edges.
- Все ARM64 image manifests проверены; Compose закреплён digests.
- Manual OpenTelemetry spans, Jaeger, защищённый Prometheus endpoint,
  provisioned Grafana dashboard и trace ID в UI.
- Opt-in demo fault injection без HTTP mutation endpoint, real retry traces.
- 38 tests PASS; real Qdrant outage/recovery без reseed; bounded readiness CLI.
- Load baseline по трём routes: concurrency 1/2, 30 s; high 429 rate отражён явно.
- Process-level offline socket guard PASS; границы проверки документированы.
- Подробный сценарий видео 6:30 и ответы для защиты; запись завершена (см. выше).

### Changed — semantic router pivot (2026-12-08)
- Тема заменена на согласованный semantic routing без генеративной LLM.
- Добавлены applicability исходной рубрики и новая baseline требований.
- ADR-0001/0002 помечены superseded proposals; принятый ADR-0003 сохранён
  и superseded новым ADR-0004; ADR-0005 описывает local identity/state.
- Обновлены архитектура, C4 L1–L4, Deployment, Sequence, ER, graph и runbooks.
- Написан первый SQL slice: sessions, routing adapter, LangGraph, уточнение,
  bounded retry, параметризованный PostgreSQL handler и synthetic ticket seed.
- После разрешённой установки: 29 tests PASS без skips, включая реальный SQL E2E.
- Добавлены uv.lock, pinned ARM64 PostgreSQL, model preparation/manifest,
  validation/test datasets и evaluation CLI; independent test Macro-F1=0.741.
- Добавлена простая web-страница; browser load и отдельный socket HTTP smoke PASS.

### Added
- Паспорт проекта, требования MVP и критерии приёмки.
- Три ADR со сравнением вариантов и обозначением открытых согласований.
- C4 Context и Container в Mermaid.
- Стартовый Python package с FastAPI liveness endpoint.
- Compose для PostgreSQL, Neo4j Community и Qdrant.
- Инструкция локального запуска на macOS Apple Silicon.

### Runtime profile and roadmap
- Три маршрута проверены; HA/durable recovery, SSO и production isolation — направления развития.
- Routing v1: coverage 43.3%, instruction recall 2/6; следующий этап — новый holdout.
- Concurrency=1: при двух клиентах 95–97% busy/429, отдельно от useful RPS.
- Offline guard проверяет процесс Python; native/VM egress — отдельный этап.
- Для исторической синтетической озвучки выполнена техническая проверка потоков;
  полное ручное прослушивание остаётся пользовательской проверкой.
- Тема согласована; применимость исходной рубрики отражена отдельно.

## Streaming и актуализация архитектуры

- SSE на POST /api/query, потоковый непроверенный черновик, финальная проверка,
  fallback к выдержкам и отмена при disconnect; JSON compatibility сохранена.
- Обновлены C4, sequence, архитектура, требования, traceability и runbooks;
  добавлены ADR-0008 и streaming-v1. Старые измерения и видео отмечены как история.
- Проверено: 48 Python tests, 18 subtests, 5 Node UI tests; 14 live tests skipped.
