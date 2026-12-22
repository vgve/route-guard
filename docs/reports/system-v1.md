# Full local MVP checks — 2026-12-08

> Исторический материал до SSE. Числа, кадры и результаты ниже сохранены как evidence
> прежней версии; потоковый черновик они не подтверждают. Текущая архитектура:
> [ADR-0008](../adr/0008-streaming-drafts.md), проверки: [streaming-v1](../reports/streaming-v1.md).

## Выполнено

- Все 6 сервисов запущены в отдельном Colima profile `secure-router`.
  Для каждого выбранного tag проверен linux/arm64 manifest; Compose хранит digest.
- Реальный seed выполнен **дважды**: 3 tickets, 12 instruction chunks,
  3 equipment models, 12 explicit `HAS_REGULATION` edges. Qdrant existing payload
  сравнивается до записи; изменённые данные не перезаписываются.
- `RUN_LIVE_SQL=1 RUN_LIVE_FULL=1 uv run --frozen --env-file .env python -m unittest discover -s tests -v`:
  **38 PASS, 0 skipped**, первый полный прогон 12.640 s.
  Unit doubles только в явно обозначенных unit tests; live sources реальные.
  Финальный прогон после exporter isolation: **38 PASS, 0 skipped, 11.316 s**.
- Final static gates: Ruff PASS, `uv lock --check` PASS (117 packages),
  Compose config PASS; 25 Python files parsed, TOML/dashboard JSON/local
  Markdown links PASS. Secrets/models/runtime artifacts подтверждены git-ignored.
- Bounded readiness CLI реально выполнен: PostgreSQL/Qdrant/Neo4j READY.
- Vector route возвращает DOC-001 для очистки фильтра.
  Exact private vector с ACL operator не возвращает DOC-004/закрытый текст,
  при этом возвращает 5 разрешённых результатов (фильтрация до top-k).
- Graph route возвращает 4 фактических пути Equipment X→Document для engineer.
  Прямой data-layer вызов с operator возвращает только 3 public documents;
  публичный API вообще запрещает graph route для operator.
- Неизвестная модель → not_found; Cypher payload не расширяет MATCH.
- Настоящий encoder+HTTP clarification → выбор ticket_status → ТО-104.
- Дополнительный socket HTTP demo: operator выбирает equipment_regulations
  после настоящего clarification → 403; погодный OOS → unsupported.
- `/metrics` отклоняет обычный user token; Prometheus service token проходит.
- Реальный Qdrant временно остановлен командой Compose: API вернул
  503 / source_unavailable / instruction_search, без fallback.
  После старта контейнера поиск восстановился **без повторного seed**.
  Evidence: `artifacts/source-outage-v1.json`.
- Browser: новая страница загрузилась; неверный login показал понятный отказ,
  поле password очистилось. Полный автоматизированный authenticated browser flow
  выполнен: 9 сцен PASS в rehearsal-v1 и video-v2, включая три маршрута,
  ACL, clarification/resume, forbidden, OOS, retry trace и Grafana.

## Запись и проверка видео

`artifacts/video-v2/secure-router-demo.mp4`: 392.021333 s (6:32),
9 031 767 bytes (8.61 MiB), H.264 1280×900 + AAC stereo 48 kHz.
Фактический ffprobe подтверждает оба потока; полное декодирование
`ffmpeg -v error -xerror ... -f null -` завершилось с кодом 0.
`checks.json` содержит 9 PASS и retry trace с двумя попытками.

Просмотрены извлечённые кадры на 10, 50, 90, 140, 180, 230, 290, 330
и 380 s (все девять глав), сохранены в `review-contact-sheet.jpg`.
В просмотренных кадрах открытых credentials нет. Проверены masked password
input, очистка поля после входа и отсутствие вывода session token в UI.
В 18 текстовых артефактах записи совпадений с секретами окружения не найдено.
Это выборочная визуальная проверка, не покадровый аудит всего видео.
Полное ручное прослушивание не выполнялось.
Запись автоматизирована, смонтирована по главам, озвучка синтетическая Milena.

## Настоящая observability

`uv run --frozen --env-file .env python -m knowledge_platform.verify_observability`
выполнен успешно. Это не screenshot-only proof:

1. Opt-in DEMO_MODE + один искусственный transient → ok.
   Jaeger trace `5e12f932f7b66e3867c7c74153179917`.
2. Два искусственных transient → source_unavailable.
   Jaeger trace `e12b5e5a36307c6093e7e9c47cd5bbb4`.
3. В обоих traces реально найдено **2 execute_handler + 1 bounded_retry**.
4. В returned Jaeger JSON не найдены тестовый текст запроса и значения
   проверенных credentials. Unit span test также проверяет отсутствие raw exception.
5. Prometheus target `secure-router` UP, `router_requests_total` доступен.
6. Grafana API подтвердил provisioned dashboard `Secure Semantic Router`.

Trace IDs временные: Jaeger memory-only/2000 traces, нагрузка и restart могут
вытеснить их. Структура проверки воспроизводима, raw JSON в artifacts.
Runtime labels не содержат user/document/query/trace ID.
Trace успешного demo retry также открыт в Jaeger browser UI: 10 spans,
видны две execute_handler и bounded_retry; screenshot получен.

## Проверенные версии образов

| Candidate tag | ARM64 digest |
| --- | --- |
| postgres:17-bookworm | f3f92abad8b8105cb7e2bb5d76433640025be3221ce9758ba0ebcf0e115a73a9 |
| qdrant/qdrant:v1.13.4 | 3dca702100fee14a814f65a13d561b839a895e56b1f481b98a2a05091aafcea5 |
| neo4j:5.26-community | a7f4a477fdf946f2691a1ebabc23213f7fcb539303d57a5dc0a89f4049073ce6 |
| jaegertracing/all-in-one:1.76.0 | 6ecdbc53defdcc67e5be4721a6e709c1056206ce63d99f2db75b772dddef0e93 |
| prom/prometheus:v3.8.0 | cc649966cfe845a1d1b1c8b396fa4e530f4298fdafaa27793d9e501797238456 |
| grafana/grafana:12.3.0 | fb238b17317d9dc532b5dd9008862e3a5c1a248da2c27f420446d3e068a79c46 |

Проверены доступность, архитектура и текущие сценарии.
Vulnerability audit — отдельный вид проверки.
Jaeger v1 all-in-one выбран для локального учебного профиля; для production
развёртывания версия и lifecycle проверяются отдельно.

## Область проверки и следующий этап

HA, durable crash recovery, SSO/TLS и security penetration audit относятся
к дальнейшему развитию. Показатели classifier baseline приведены в отдельном report.
Offline evidence относится к Python socket guard, см. offline runbook.
Видео записано; Mermaid source создан, visual render всех диаграмм не проверен.
При SIGTERM наблюдалось предупреждение Python resource_tracker о semaphore cleanup;
приложение завершилось, сохранность данных Qdrant после restart проверена.
