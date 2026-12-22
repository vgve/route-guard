# Architecture Decision Records

ADR фиксирует значимое решение, критерии, альтернативы и последствия.
Accepted не означает, что реализация или эксплуатационная проверка уже завершена.
Изменение принятого решения оформляется новым ADR с ссылкой на предыдущий.

| ADR | Решение | Статус |
| --- | --- | --- |
| [0001](0001-retrieval-without-generative-llm.md) | Retrieval без генеративной LLM | Superseded proposal |
| [0002](0002-modular-backend.md) | Модульный backend и локальный Compose | Superseded proposal |
| [0003](0003-local-storage-stack.md) | Старое назначение трёх БД | Superseded; исходный текст сохранён |
| [0004](0004-semantic-router.md) | Semantic router и новое назначение БД | Accepted for prototype |
| [0005](0005-local-auth-state.md) | Local identities и TTL state | Accepted for prototype |
| [0006](0006-observability-and-source-boundaries.md) | Local observability/source boundaries | Accepted for prototype |
| [0007](0007-optional-local-generation.md) | Опциональный ответ по PDF через локальную Ollama | Accepted for prototype |


| [0008](0008-streaming-drafts.md) | SSE и непроверенный черновик, отмена и JSON compatibility | Accepted for prototype |

В каждом ADR рассматриваются выбранный подход и три альтернативы.
Для новых решений используйте [шаблон](template.md).
