# Traceability

[Требования](requirements.md) и результаты проверок.

| Requirement | Implementation / design | Проверка и статус |
| --- | --- | --- |
| AUTH-01 | security.py IdentityService; main.py login | core + real API auth/role spoofing PASS |
| AUTH-02 | security.py authorized; workflow.py authorize | policy/clarification bypass unit PASS; real operator graph denied |
| DATA-01 | tickets.py; seed.py | real model + PostgreSQL E2E/ACL PASS |
| DATA-02/03 | retrieval.py; corpus.py; test_live_sources.py | Real vector/graph routes, ACL, actual paths, unknown ID PASS |
| PDF-01 | ingest_pdf.py; retrieval.py; test_pdf.py | 2026-12-15: extraction из PDF, page/hash provenance, ACL и repeat ingestion PASS; [отчёт](reports/pdf-search-v1.md) |
| GEN-01 | generation.py; workflow.py; test_generation.py; test_live_generation.py | 2026-12-15: optional local answer, digest pin, fallback, browser/Jaeger PASS; [отчёт](reports/generation-v1.md) |
| ROUTE-01/02 | routing.py; evaluate.py; datasets | policy PASS; CPU evaluation выполнено, test Macro-F1 .741, методика в report |
| FLOW-01 | workflow.py StateGraph | real workflow PASS |
| FLOW-02 | security.py ExpiringStore; workflow.py | Unit checks PASS; real encoder + HTTP clarification/resume PASS |
| FLOW-03 | workflow.py execute/retry | bounded retry unit PASS; реальный PostgreSQL lock timeout → 503 |
| SEC-01 | tickets.py/retrieval.py fixed SQL/Cypher | Real SQL/Cypher injection payload checks PASS |
| SEC-02 | main.py BodyLimit; security.py; workflow.py | text limits/body HTTP tests PASS |
| SEC-03 | mask_pii, safe status errors | limited mask PASS; safe exception logger capture PASS; full third-party audit pending |
| SEC-04 | infra/compose.yaml; faults.py | All ARM64 manifests/digests, loopback; opt-in faults verified |
| SEED-01 | seed.py/corpus.py | Seed выполнен дважды, 3 tickets/12 chunks/3 equipment/12 edges |
| OBS-01/02 | telemetry.py; infra/grafana; verify_observability.py | Real Jaeger node traces, protected Prometheus scrape and Grafana API PASS |
| UI-01 | web, record_educational_demo.py | [Пять проверок в браузере](reports/video-educational.md) |
| EVAL-01 | evaluate.py; datasets; reports/classification-v1.md | Реальные validation/test v1 выполнены; зафиксирован воспроизводимый baseline |
| PERF-01 | benchmark.py; reports/load-v1.md | 6 реальных прогонов, C=1/2 × 3 routes, по 30 s; high rejection at C=2 |
| OFF-01 | offline_check.py; runbooks/offline.md | Process-level socket guard PASS; full host/VM isolation unverified |
| REP-01 | uv.lock; prepare.py; Compose | Lock/model manifest/all ARM64 digests verified |
| DOC-01 | [Шпаргалка](delivery/defense-faq.md), архитектура и ADR | [13 схем Mermaid](reports/mermaid-rendering.md). Полное видео длится 10:39, что превышает ориентир 5–7 минут. |
| DOC-02 | record_educational_demo.py и [материалы защиты](delivery/README.md) | Презентация из 23 слайдов и [обучающее видео](reports/video-educational.md) длительностью 10:39. Все пять кейсов и проверка декодирования пройдены. |

| Requirement | Implementation | Evidence |
| --- | --- | --- |
| STREAM-01/03 | generation.py, streaming.py, workflow.py, main.py | test_streaming.py: fragments, validation, SSE/JSON contract PASS |
| STREAM-02 | query_events cleanup; UI AbortController | cancellation/lock test и Node draft lifecycle/stale events PASS |


Поток проверен [в браузере с Ollama](reports/video-educational.md). Время до первого токена и буферизацию прокси отдельно не измеряли.
