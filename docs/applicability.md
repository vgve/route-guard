# Применимость исходной рубрики

Согласована альтернативная тема; детальное изменение критериев преподавателем
не подтверждено. Таблица — наше прозрачное сопоставление, а не решение комиссии.

| Исходное требование | Решение в новой теме | Статус применимости |
| --- | --- | --- |
| C4 L1–L4, Deployment, Sequence, ER, права | Диаграммы маршрутизатора и источников | Сохраняется |
| ERP/CRM, каналы | Синтетический seed, один browser UI | Локальный демонстрационный профиль |
| Микросервисы, API Gateway | Modular monolith, FastAPI boundary | Архитектура локального стенда |
| Vector DB | Qdrant для инструкций | Сохраняется |
| Orchestrator, нелинейный workflow | LangGraph с clarify/retry/error | Сохраняется |
| Frontend | Статическая HTML-страница | Сохраняется в минимальном виде |
| LLM Serving, vLLM/SGLang/TGI | Baseline без LLM; опционально native Ollama/Qwen3 1.7B | Расширение 2026-12-15; не реализация перечисленных serving frameworks |
| AWQ/GGUF, KV-cache, tokens/sec | Baseline: latency/RPS, coverage/accuracy; optional Q4_K_M в Ollama | Новые generation benchmarks отдельно; baseline не переносится |
| Русский язык модели | Multilingual pretrained encoder | Сохраняется; качество проверяется локально |
| GPU, балансировка, DMZ, Vault | CPU encoder, Metal для Ollama, loopback, локальные secrets | Production-инфраструктура — отдельный этап |
| Memory, Planner, Agent Loop | Краткоживущее состояние workflow, фиксированный graph | Адаптация; автономного планирования нет |
| Tools interface / execution | Типизированные read-only handlers | Адаптация |
| Guardrails | Authn/authz, input/output checks, ACL | Сохраняется без LLM-specific claims |
| Rerank, Advanced RAG | Не требуются для трёх маршрутов | Вне scope выбранной темы |
| «Не принято без GraphRAG» | Graph lookup не является GraphRAG | Выбрана отдельно согласованная тема semantic routing |
| Чанки, векторы, RBAC | Короткие инструкции, embeddings, две роли | Сохраняется |
| История и логи | TTL состояния, технические события без текста | Упрощение; нет бессрочной истории запросов |
| OpenTelemetry, Prometheus/Grafana | Реальный local stack, trace/scrape/dashboard проверены | Сохраняется |
| Monorepo/src/infra/docs/ADR/changelog | Существующий репозиторий | Сохраняется |
| POC, видео, нагрузка | Реальный POC и load baseline на M4 Pro; видео 6:32 | POC/нагрузка выполнены; video-v2: 9 сцен PASS, H.264/AAC проверен |

На защите назвать отличия: нет GraphRAG; baseline без генерации, опциональный
Ollama serving добавлен позже; модульный backend вместо микросервисов.
Старое видео демонстрирует baseline. Если требуется формальная оценка по
старой рубрике, передать эту таблицу преподавателю для подтверждения.
