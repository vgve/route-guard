# Offline verification

## Выполненная проверка 2026-12-08

```bash
uv run --frozen --env-file .env python -m knowledge_platform.offline_check
```

PASS: холодная загрузка локального encoder, 3 реальных источника, HTTP clarification
и локальный OTLP export. **0 внешних Python socket attempts**.
Guard self-test намеренно отклоняет `getaddrinfo("example.org", 443)` до начала
runtime-проверки; его счётчик затем сбрасывается.
Evidence: `artifacts/offline-v1.json`, создаётся exclusively.

Метод: внутри отдельного процесса запрещены внешние
`socket.connect/connect_ex/getaddrinfo/sendto`; разрешён loopback.
Это process-level проверка. Wi-Fi/Ethernet/VPN оставались включены.
Native C libraries, DNS вне Python и egress контейнеров относятся к отдельной
проверке host/VM isolation; текущий результат описывает только Python socket guard.

## Подготовленные artifacts

`uv.lock`/`.venv`, local model snapshot + hashes, все ARM64 images + digests,
seed, secrets вне Git. Encoder: local directory, `local_files_only=True`,
`trust_remote_code=False`, offline env flags.
LangSmith выключен; OTel endpoint/headers/resource/session заданы локально,
Qdrant/Neo4j/Grafana telemetry/update calls отключены настройками.

## Более строгая ручная проверка перед записью

1. Сохранить отчёты и убедиться, что ни одному сервису не нужен pull/install.
2. С согласия владельца отключить внешние сети, сохранив loopback/Colima networking.
   Автоматически настройки firewall/VPN не менялись.
3. Запустить существующие контейнеры с `--pull never`, нативное приложение
   через `uv run --offline --frozen --no-sync --env-file .env ...`.
4. Пройти UI: 3 routes, уточнение, role denial, trace/metrics.
5. Зафиксировать способ наблюдения сетевого трафика native process и VM,
   cold-start и ограничения видимости; добавить результат отдельным отчётом.

Отключение Wi-Fi само по себе не доказывает блокировку Ethernet/VPN и VM interfaces.
Нельзя заменить фактическую проверку словами «всё локальное».

## Актуальность потокового режима

Текущий UI получает SSE: sources, delta (непроверенный черновик), done.
При отказе финальной проверки или обрыве черновик удаляется. JSON-клиенты
сохраняют прежний контракт; HTTP 403/429 в открытом SSE заменены статусами
forbidden/busy внутри done при HTTP 200. Автоматического reconnect нет.
Для повторной демонстрации добавить показ пометки черновика, финализации,
отказа и отмены; старые видео и offline/load evidence не подтверждают SSE.
Подробный сценарий проверки: [Ollama](ollama.md).
