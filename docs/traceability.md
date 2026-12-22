# Traceability

Дата baseline: 2026-12-08. «Написано» не означает интеграционно проверено.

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
| UI-01 | src/knowledge_platform/web; record_demo.py | Browser load/negative login PASS; authenticated browser rehearsal/video-v2: 9 сцен PASS |
| EVAL-01 | evaluate.py; datasets; reports/classification-v1.md | Реальные validation/test v1 выполнены; зафиксирован воспроизводимый baseline |
| PERF-01 | benchmark.py; reports/load-v1.md | 6 реальных прогонов, C=1/2 × 3 routes, по 30 s; high rejection at C=2 |
| OFF-01 | offline_check.py; runbooks/offline.md | Process-level socket guard PASS; full host/VM isolation unverified |
| REP-01 | uv.lock; prepare.py; Compose | Lock/model manifest/all ARM64 digests verified |
| DOC-01 | architecture/diagrams; ADR; demo.md | Видео 6:32 записано и декодировано без ошибок; кадры 9 глав просмотрены; visual render Mermaid: 13/13 PASS; см. reports/mermaid-rendering.md |
| DOC-02 | record_short_demo.py; docs/delivery | PPTX 17 слайдов; короткое видео 2:04, 9 глав PASS, FFmpeg decode PASS; см. reports/video-short.md |

| Requirement | Implementation | Evidence |
| --- | --- | --- |
| STREAM-01/03 | generation.py, streaming.py, workflow.py, main.py | test_streaming.py: fragments, validation, SSE/JSON contract PASS |
| STREAM-02 | query_events cleanup; UI AbortController | cancellation/lock test и Node draft lifecycle/stale events PASS |

Live SSE, proxy buffering и TTFT остаются непроверенными. DOC-02 описывает
исторические бинарные материалы до SSE; их повторная запись не выполнялась.


## Изменение: потоковый UI

Текущий режим: SSE-черновик с финальной проверкой; JSON API сохранён.
См. [контракт](specs/router.md), [ADR-0008](adr/0008-streaming-drafts.md)
и [проверки streaming](reports/streaming-v1.md).

| Requirement | Implementation | Evidence |
| --- | --- | --- |
| STREAM-01/03 | generation.py, streaming.py, workflow.py, main.py | test_streaming.py: fragments, validation, SSE/JSON contract PASS |
| STREAM-02 | query_events cleanup; UI AbortController | cancellation/lock test и Node draft lifecycle/stale events PASS |

Live SSE, proxy buffering и TTFT остаются непроверенными. DOC-02 описывает
исторические бинарные материалы до SSE; их повторная запись не выполнялась.
