# ADR-0006: Локальная observability и независимые source adapters

- Статус: Accepted for prototype (2026-12-08)
- Требования: DATA-02/03, SEC-03/04, OBS-01/02, FLOW-03.

## Контекст

CPU router исполняется нативно, три источника в Colima. Нужны видимые реальные
ветви/retries без передачи query/password/документов в trace.

| Вариант | Плюсы | Минусы |
| --- | --- | --- |
| **Manual OTel spans, Jaeger, Prometheus/Grafana local; native API** | Контроль allowlist attributes, знакомые dashboards, CPU native | Больше контейнеров, host.lima.internal для scrape |
| Автоматическая HTTP/DB instrumentation | Меньше кода | Риск записи URL, SQL params и exception content; труднее доказать privacy |
| Hosted tracing/metrics | Удобная эксплуатация | Внешний API, аккаунт, нарушение локального scope |
| Только JSON logs и таймеры | Минимум инфраструктуры | Нет полноценной распределённой trace-навигации и требуемого dashboard |

## Решение

Span `query` и child span каждого LangGraph node. Attributes только outcome,
route, attempt; exception auto-recording отключён. Нет auto-instrumentation
HTTP/SQL/Neo4j и raw state. Trace ID возвращается пользователю; Jaeger — отдельная
администраторская поверхность на loopback, не часть пользовательского ответа.
Explicit resource/headers/session исключают наследование cloud exporter/proxy config.
LangSmith tracing принудительно выключен.

Метрики: requests по route/outcome, request latency, node latency, handler attempt
latency, retries. Нет user/query/document/trace ID в labels (ограниченная cardinality).
`/metrics` требует отдельный service token; user bearer туда не подходит.

Jaeger memory-only: максимум 2000 traces, restart теряет данные. Prometheus:
retention 2 дня / 256 MB. Grafana: provisioned local datasource/dashboard, пароль
из .env, sign-up и внешние update/analytics проверки выключены.
Все published ports — loopback. У локального владельца стенда административный
доступ к diagnostics; production authentication/network isolation не заявляется.

Qdrant HTTP — fixed API body, ACL filter до top-k и проверка payload перед output.
Neo4j — fixed Cypher depth 1, ACL обоих узлов, driver internal retries выключены,
чтобы общий retry budget задавал LangGraph. Не используются label/type/query
fragments из пользовательского текста. Нет fallback между источниками.

Demo fault injection только process startup env `DEMO_MODE=1` и bounded count 1/2.
Публичного HTTP endpoint включения нет. UI обозначает demo mode; в записи прямо
объяснять искусственный сбой. Настоящий DB timeout дополнительно проверяется
через временную транзакционную блокировку таблицы.

## Последствия

Наблюдаемость не делает стенд production HA. Старый Jaeger all-in-one v1 выбран
для компактного учебного запуска; требуется отдельная оценка lifecycle/security
перед промышленным использованием. Наличие fixed versions/digests не означает
прохождение vulnerability audit.
