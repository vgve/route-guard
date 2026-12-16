# Load baseline v1 — macOS, 2026-12-08

> Исторический прогон без генерации, до PDF ingestion/Ollama.
> Текущий генеративный режим описан в [generation-v1](generation-v1.md);
> приведённые ниже RPS/latency относятся к конфигурации этого прогона.

## Условия

macOS 15.7.1. Фактический CPU по `sysctl`: **Apple M4 Pro, 14 logical cores**, RAM 24 GiB.
Исходный бриф называл M4; здесь используем результат измерения.
Colima: 4 CPU / 8 GiB / disk budget 40 GiB. Native Python 3.12.16, CPU encoder,
один Uvicorn worker, максимум один исполняющийся query, без очереди.
Все 6 контейнеров работали, OTel export и Prometheus scrape включены.

3 заявки, 12 синтетических инструкций, 3 модели, 12 graph edges.
По одному фиксированному корректному запросу на маршрут, пользователь engineer.
10 warmup requests перед серией каждого route, login вне measured path.
Concurrency=1 и 2, **30 секунд на сочетание**, один повтор, warm connections.
Это baseline маленького корпуса, не capacity/SLO certification.
Случайные перефразировки не использовались: routing quality измерено отдельно.

Команда:

```bash
uv run --frozen --env-file .env python -m knowledge_platform.benchmark --duration 30 --concurrency 1 2 --output artifacts/load-v1.json
```

## Результаты

p50/p95 ниже относятся **только к успешным** запросам. Error rate включает busy.

| Route | C | Requests / successes | Completed RPS | Useful RPS | p50 ms | p95 ms | Error rate |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| ticket_status | 1 | 1149 / 1149 | 38.28 | 38.28 | 25.82 | 28.43 | 0% |
| ticket_status | 2 | 24588 / 963 | 818.95 | 32.07 | 30.58 | 36.49 | 96.08% |
| instruction_search | 1 | 391 / 391 | 13.01 | 13.01 | 76.66 | 84.35 | 0% |
| instruction_search | 2 | 24274 / 671 | 808.90 | 22.36 | 43.39 | 50.22 | 97.24% |
| equipment_regulations | 1 | 1384 / 1384 | 46.12 | 46.12 | 21.28 | 23.64 | 0% |
| equipment_regulations | 2 | 24921 / 1166 | 830.45 | 38.86 | 25.59 | 31.25 | 95.32% |

В C=2 все ошибки — `busy`/429. Нельзя объявлять 800 RPS производительностью
маршрутизатора: это преимущественно быстрые отказы.
All-response p50/p95 (ms) при C=2: SQL 1.116/2.615, vector 1.139/2.495,
graph 1.140/5.199 — они скрывают latency полезной работы.

Vector C=2 имеет меньше latency успешных запросов, чем C=1. Один последовательный
прогон не позволяет уверенно объяснить вариацию CPU/warm state; это не доказательство
ускорения от concurrency. Для capacity-выводов нужны повторы/перемешивание порядка.

## Ресурсы

Один `docker stats` snapshot во время прогона (не peak/RSS всей VM):

| Container | Memory | CPU |
| --- | ---: | ---: |
| Neo4j | 587.5 MiB / 1.5 GiB | 10.08% |
| Grafana | 80.26 MiB / 512 MiB | 0.21% |
| Qdrant | 28.92 MiB / 768 MiB | 0.03% |
| PostgreSQL | 27.17 MiB / 768 MiB | 0% |
| Jaeger | 18.23 MiB / 384 MiB | 0.17% |
| Prometheus | 15.3 MiB / 384 MiB | 0.07% |

Native API RSS после нагрузки: 407344 KiB (~398 MiB), не peak.
Полный host memory profile и потребление VM в течение всей серии не измерялись.
После baseline exporter получил дополнительную изоляцию inherited
resource/header/proxy environment; workflow, thresholds и handler logic не менялись.

## Вывод

Стенд настроен для последовательной работы одного пользователя.
При C=2 контроль конкурентного доступа возвращает 429 для 95–97% запросов;
в отчёте эта категория учитывается отдельно от полезных ответов.
Следующий этап масштабирования — bounded queue и явный CPU inference budget
с отдельным нагрузочным отчётом.
