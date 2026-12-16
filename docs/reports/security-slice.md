# Security checks — PostgreSQL slice

Этот отчёт сохраняет историю SQL-среза. Дополнительные реальные проверки
Qdrant/Neo4j, trace privacy и source outage: [system-v1](system-v1.md).

2026-12-08. Scope: локальный prototype, не аудит всей системы.

| Проверка | Реальный результат | Evidence |
| --- | --- | --- |
| Без auth | 401 | LiveSqlTests.test_missing_auth_and_spoofed_role |
| Role в request | 422 | Тот же реальный API test |
| Operator graph route | 403 после настоящего classifier | LiveSqlTests.test_operator_forbidden_graph |
| Private/missing ticket | Одинаковые not_found и пустой items; engineer видит private | LiveSqlTests.test_hidden_and_missing_tickets |
| SQL injection payload | Только фиксированный SELECT, одна разрешённая row; таблица доступна после вызова | LiveSqlTests.test_real_sql_injection_payload_and_unknown_id |
| Реальный DB timeout | ACCESS EXCLUSIVE lock приводит к controlled 503 | LiveSqlTests.test_real_statement_timeout_and_bounded_retry |
| Bounded retries | 1 transient → success на второй; many failures → ровно 2 | Unit FakeHandler, явно не интеграция |
| Clarification bypass | Запрещённый выбранный route не вызывает handler | Unit FixedRouter/FakeHandler |
| Owner/TTL/replay | Запрет чужого/просроченного/повторного ID | ExpiringStore unit test |
| Input/body limits | >500 символов запрещено, body >8192 → 413 | Core/HTTP tests |
| Sensitive error log | Sentinel query/exception отсутствуют в captured logger и response | ApiTests.test_exception_content_not_logged_or_returned |
| UI load | CSP frame-ancestors none; JS доступен; browser console без ошибок | HTTP test и browser snapshot |

SQL statements фиксированы, runtime transaction read-only. DSN сейчас принадлежит
локальному prototype DB owner; отдельная read-only DB role остаётся улучшением.
Нет SQL, сгенерированного из пользовательского текста.

Область log test — application logger; полный traffic capture и third-party
библиотеки проверяются отдельно. Cypher/vector access tests относятся к следующему этапу.
Graph/Qdrant сейчас не запущены. Полный password brute-force/security audit,
production TLS/SSO и угрозы от владельца macOS вне scope этой проверки.
Fault injection доступен только тестовым fake handler, публичного endpoint нет.
