# Classification baseline v1 — 2026-12-08

Отчёт оценивает encoder-маршрутизатор, а не текст ответа генеративной LLM.
С 2026-12-15 к успешному PDF-поиску добавлена опциональная Ollama;
её проверки описаны в [generation-v1](generation-v1.md).

Реальный CPU encoder `intfloat/multilingual-e5-small`,
revision `614241f622f53c4eeff9890bdc4f31cfecc418b3`.
Sentence-transformers 5.7.0 / torch 2.15.0 / Python 3.12.16, macOS arm64.
CPU, normalized embeddings, dimension 384, max sequence length 512;
query prefix для route examples и user text, score = max cosine по route.
Весовой dtype smoke: torch.float32. В этом окружении defaults PyTorch:
10 intra-op / 14 inter-op threads (проверено отдельным Python process).
Thread counts кодом не переопределяются; при воспроизведении на другом CPU
записывать эти значения, не обещать идентичную latency.

9 route examples отделены от validation (30) и test (30). Сетка threshold
0.65–0.95 с шагом .01, margin .005–.100 с шагом .005. Цель на validation:
Macro-F1 по пяти outcomes. Выбраны **threshold .87, margin .035**.
Параметры записаны до test; после test не изменялись.

| Metric | Validation | Independent test |
| --- | ---: | ---: |
| Macro-F1 (3 routes, abstention = FN) | 0.9394 | 0.7410 |
| Macro-F1 (5 outcomes) | 0.9017 | 0.6648 |
| Auto-routing coverage (все запросы) | 53.33% | 43.33% |
| Accuracy among auto-routed | 100% | 92.31% (12/13) |
| Clarification rate | 26.67% | 16.67% |
| OOS rejection recall | 83.33% | 83.33% (5/6) |
| OOS falsely auto-routed | 0% | 0% (0/6) |

## Confusion matrix test

Строки — истинный label, столбцы — решение; ambiguous target = clarify.

| Actual \ Predicted | ticket | instruction | regulations | clarify | unsupported |
| --- | ---: | ---: | ---: | ---: | ---: |
| ticket_status | 4 | 0 | 0 | 1 | 1 |
| instruction_search | 0 | 2 | 0 | 0 | 4 |
| equipment_regulations | 0 | 0 | 6 | 0 | 0 |
| ambiguous | 0 | 0 | 1 | 3 | 2 |
| unsupported | 0 | 0 | 0 | 1 | 5 |

## Интерпретация результатов и следующий этап

Recall инструкций составил 2/6; один многозначный запрос классифицирован как
graph route. Эти наблюдения задают приоритеты расширения validation-набора.
В OOS-подвыборке получено 0/6 false routes; оценка относится к этим шести примерам.
Оба набора синтетические и составлены одним процессом разработки.
Результат используется как воспроизводимая отправная точка для следующего
этапа — внешней независимой оценки.

Следующая итерация: расширить examples/validation за счёт новых независимо
составленных перефразировок и write requests, затем **новый holdout test v2**.
Не подбирать пороги по ошибкам test v1 и не выдавать повторный v1 за независимый.
Routing ошибки не обходят server-side ACL.

## Воспроизведение и provenance

Команды реально выполнены (output-файлы создаются exclusively, не затираются):

```bash
uv run --frozen --env-file .env python -m knowledge_platform.evaluate calibrate --model-path models/multilingual-e5-small --output artifacts/validation-v1.json
uv run --frozen --env-file .env python -m knowledge_platform.evaluate test --model-path models/multilingual-e5-small --output artifacts/test-v1.json
```

Для нового запуска задавать новые `--parameters`/`--output`, не удалять историю.
Локальные raw JSON в artifacts содержат индексы/labels/predictions, без секретов.

SHA-256:
- validation: `9c842f2859ffc89524fd31b3922c4d0b56766d44a8b2bd159ac3fc774b633723`
- test: `5aca59a0ec1990c923ef8d1a4689430e4e6264bdc5756c8e6f5f8d5d487cd031`
- examples: `2b13abf1864677094293b478cbcb58e51f42b5becbad26134e72e9cd7c7b14e4`
