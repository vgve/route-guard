# Видео и защита: сценарий 6 минут 30 секунд

> Актуальные материалы с PDF ingestion и Ollama:
> [презентация и немое видео v4](delivery/README.md),
> [текст к видео](delivery/speech-video.md).
> Ниже сохранён исторический сценарий v2 без генеративной модели.

Сценарий подготовлен; полный автоматизированный browser-прогон прошёл.
Видео записано: [secure-router-demo.mp4](../artifacts/video-v2/secure-router-demo.mp4), 6:32, русская
синтетическая озвучка. Все 9 сцен PASS; полное декодирование без ошибок.
Формат H.264/AAC, 1280×900, 8.61 MiB. Просмотрены контрольные кадры всех
девяти глав; полное ручное прослушивание не выполнялось.
Запись и её артефакты описаны в [runbook](runbooks/record-demo.md).
Ниже — сценарий ручного выступления; автоматическая версия использует
синтетическую озвучку и монтаж по главам.
Не открывать `.env`, Network request headers или password fields с показом текста.

## Подготовка записи

1. Выполнить [runbook](runbooks/local-macos.md), `ready`, full tests.
2. Открыть вкладки: UI `:8000`, Jaeger `:16686`, Grafana `:3000`, C4 Container,
   classification report и load report. Войти в Grafana **до** записи.
3. Для fault demo поднять отдельный процесс `:8001` командой из runbook с
   `DEMO_MODE=1 DEMO_FAIL_COUNT=1 DEMO_FAIL_ROUTE=ticket_status`.
   Не посылать в него ticket query до нужного момента: budget расходуется один раз.
4. Пароли operator/engineer — локальные из `.env`, не defaults. Во время записи
   показать только masked password input; в trace/metrics credentials не включены.
5. Не запускать нагрузку одновременно: она вытесняет Jaeger memory traces и
   мешает последовательному demo. Dashboard можно показать за интервал baseline
   либо сделать несколько обычных запросов перед записью.

## Тайминг и текст

### 0:00–0:40 — задача

«Это защищённый семантический маршрутизатор запросов обслуживания оборудования.
Тема роутинга без генеративной LLM согласована преподавателем. Компактная
pretrained multilingual модель выбирает обработчик, но не формирует ответ.
Это не GraphRAG и не multi-agent система».

Показать README и applicability: поэлементной отмены исходной рубрики не было.

### 0:40–1:20 — архитектура

Показать C4 Container и коротко:
native FastAPI/LangGraph/CPU encoder; PostgreSQL tickets; Qdrant instructions;
Neo4j explicit graph; локальные Jaeger/Prometheus/Grafana.
«Classifier — не граница безопасности. Identity и права определяет сервер».

### 1:20–2:00 — SQL и защита данных

Войти operator в UI `:8000`. Запрос: **«Какой статус заявки ТО-104?»**.
Показать route, карточку, `source.system=postgresql`.
Затем **«Какой статус заявки ТО-105?»** → not_found.
«Для недоступной и отсутствующей заявки ответ одинаков; role нельзя передать
полем query». Не показывать секреты для доказательства login.

### 2:00–2:35 — vector search

Запрос: **«Как очистить фильтр?»**.
Показать DOC-001, выдержку, `source.system=qdrant` и score.
«Score — similarity, не вероятность. ACL применяется до top-k и повторно
перед выдачей. Тексты синтетические, не инструкция для реального ремонта».

### 2:35–3:15 — graph lookup

Выйти operator, войти engineer. Запрос:
**«Какие регламенты относятся к модели X?»**.
Показать четыре документа и один полный путь Equipment X→HAS_REGULATION→Document.
«Граф задан seed, автоматического извлечения знаний нет; это graph lookup».

### 3:15–4:15 — stateful clarification и запрет обхода

Выйти engineer, войти operator.
Запрос: **«Нужны статус заявки ТО-104 и инструкция по очистке фильтра»**.
Появятся варианты; выбрать ticket_status → карточка ТО-104.
«Состояние привязано к владельцу, доступно 5 минут и single-use».

Запрос: **«Хочу проверить ремонт и посмотреть регламент оборудования»**.
Проверено: варианты equipment_regulations/instruction_search.
Выбрать equipment_regulations → **403 forbidden**.
«Выбор пользователем не отменяет проверку прав».
Короткий OOS: **«Какая завтра погода в Москве?»** → unsupported.

### 4:15–5:05 — retry и диагностика

Перейти в **demo UI :8001**, войти operator, отправить ТО-104.
Обязательно сказать: **«Сейчас явно включена имитация одного временного сбоя»**.
Получен настоящий результат PostgreSQL после второй попытки.
Скопировать trace ID как администратор в Jaeger lookup.
Показать `execute_handler → bounded_retry → execute_handler` и ~100 ms delay.
«Максимум две read-only попытки; никакого fallback в другой источник».
COUNT=2 → source_unavailable уже проверен отдельным verification script.

### 5:05–5:55 — измерения

Показать Grafana и отчёты:
«На independent test из 30 запросов Macro-F1 0.741, точность auto-routing 92.3%,
при coverage 43.3%. Эти показатели задают приоритет расширения validation-набора».

«На M4 Pro/24 GiB при одном клиенте SQL 38, vector 13, graph 46 полезных RPS.
При двух клиентах 95–97% busy: так работает admission control при concurrency=1.
Useful RPS и completed RPS учитываются отдельно». Показать p95 только successful requests.

### 5:55–6:30 — offline и вывод

Показать offline report:
«При запрете внешних Python socket-вызовов прошли три настоящих источника
и уточнение, внешних попыток не было. Область проверки — процесс Python;
host/VM и native libraries проверяются отдельным этапом».

«Получен локальный POC со state в памяти. Следующий этап — расширение validation
и новый holdout. Видео демонстрирует рабочий путь и дополняет тесты и отчёты».

## Короткие ответы на вопросы комиссии — актуальная версия

- **Какие модели используются?** Multilingual-e5-small выполняет semantic routing
  и embeddings для PDF. Qwen3 1.7B через Ollama формирует ответ по разрешённой
  PDF-выдержке при `ENABLE_GENERATION=1`. Keyword matcher извлекает ID.
- **Где нелинейность?** Clarify/unsupported/authorize branches и bounded retry
  loop — реальные conditional edges LangGraph, не линейная обёртка.
- **Почему три БД?** Три разные задачи и response contracts. Для production
  такого малого корпуса возможен PostgreSQL-only, альтернативы сохранены в ADR.
- **Что значит отказоустойчивость?** Ограниченное восстановление от transient
  failures и controlled errors. HA и crash recovery не реализованы.
- **Где LLM serving?** Локальный Ollama service на `127.0.0.1:11434`, Qwen3 1.7B,
  Q4_K_M и закреплённый digest. См. [runbook](runbooks/ollama.md).
  Neo4j выполняет graph lookup; это отдельный маршрут, не GraphRAG.
- **Как устроен closed contour?** Нет внешнего runtime API; artifacts подготовлены.
  Строгая сетевая изоляция — отдельная не выполненная проверка.
- **Что улучшать первым?** Quality dataset/holdout v2 и bounded queue при
  необходимости concurrency, затем durable state и industrial identity.
- **Что измерено?** Для routing baseline — RPS, latency, coverage, selective
  accuracy и retry/error metrics. Для Ollama проверены настоящий ответ,
  PDF citation, timeout и recovery; отдельный tokens/sec benchmark — следующий этап.

## Актуальность потокового режима

Текущий UI получает SSE: sources, delta (непроверенный черновик), done.
При отказе финальной проверки или обрыве черновик удаляется. JSON-клиенты
сохраняют прежний контракт; HTTP 403/429 в открытом SSE заменены статусами
forbidden/busy внутри done при HTTP 200. Автоматического reconnect нет.
Для повторной демонстрации добавить показ пометки черновика, финализации,
отказа и отмены; старые видео и offline/load evidence не подтверждают SSE.
Подробный сценарий проверки: [Ollama](runbooks/ollama.md).
