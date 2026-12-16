# ADR-0004: Локальный semantic router вместо graph-enhanced retrieval

- Статус: Accepted for prototype; SQL slice runtime verified 2026-12-08
- Дата: 2026-12-08
- Заменяет: ADR-0001/0002 (proposed), ADR-0003 (accepted).
- Требования: ROUTE-01/02, DATA-01/02/03, FLOW-01, OFF-01.
- Дополнен 2026-12-15: [ADR-0007](0007-optional-local-generation.md) вводит
  локальную Ollama для ответа по PDF; encoder остаётся маршрутизатором.

## Контекст

На этапе 2026-12-08 автор выбрал отдельно согласованную тему routing без LLM.
Этот baseline позднее дополнен генеративным режимом; исходные критерии решения:
небольшой
демонстрируемый end-to-end на M4/24 GiB, не имитация GraphRAG.

| Вариант | Плюсы | Минусы |
| --- | --- | --- |
| **Pretrained embeddings + LangGraph + три read-only handlers** | CPU, проверяемые ответы, явные ветви | Пороги требуют validation; три БД |
| Rules/regex classifier | Предсказуемость, минимум памяти | Слабее перефразировки, не демонстрирует semantic routing |
| Обученный supervised classifier | Прямая оптимизация интентов | Нужен корпус обучения и training pipeline |
| LLM router с tool calling | Гибкость сложных запросов | Serving, ресурсы, недетерминизм, вне scope |

## Решение

Один FastAPI process, модульные security/routing/workflow/handlers; browser UI.
PostgreSQL хранит tickets, Qdrant — инструкции, Neo4j — Equipment→Document.
Авторитетные ACL каждого источника входят в синтетический seed; live policy
editing и синхронизация индексов вне MVP. Отсутствие ACL запрещает доступ.
В отличие от ADR-0003 PostgreSQL не является централизованным каталогом чанков.
Нет ingestion worker, OCR и обещания согласованной публикации трёх индексов.

Classifier сравнивает query с фиксированными примерами в памяти. Qdrant нужен
только handler поиска. Выбран encoder `intfloat/multilingual-e5-small`,
revision `614241f622f53c4eeff9890bdc4f31cfecc418b3` (HF metadata проверены).
MIT указан в metadata; model card и поставляемую лицензию сохранить при загрузке.
CPU, float32, normalized 384-dimensional embeddings, max 512 tokens.
Для routing оба текста имеют prefix `query:`, для retrieval документ — `passage:`.
ARM64 CPU inference проверен 2026-12-08; результаты последующей нагрузки
зафиксированы в [load-v1](../reports/load-v1.md) для режима без генерации.

## Последствия

LangGraph содержит фиксированный автомат, а не planner/agents. Clarification
сохраняется в ограниченной памяти процесса на 5 минут и теряется при рестарте.
Один worker обязателен. Долговечные checkpoints и HA не заявляются.
Transient source failure даёт максимум две read-only попытки; fallback в другой
источник запрещён. Локальная идентификация не заменяет промышленный SSO.

## Проверки

Security unit tests отдельно от реальных БД/encoder tests. Не объявлять весь
срез работающим до реального вызова PostgreSQL с локальной моделью.
