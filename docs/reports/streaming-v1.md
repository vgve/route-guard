# Проверка потокового ответа

Проверено при внедрении SSE, без запуска реальной Ollama и БД.

| Проверка | Результат |
| --- | --- |
| pytest tests -q из корня проекта | 48 passed, 14 skipped, 18 subtests passed |
| node --test tests/test_streaming_ui.cjs | 5 passed |
| Ruff для изменённых Python-модулей и теста | PASS |
| git diff --check после внедрения | PASS |

Protocol doubles проверяют fragmented NDJSON/UTF-8, неполные escapes,
поток до завершения, некорректные citations, truncation, oversized data,
SSE/JSON compatibility, trace ID и отмену workflow с освобождением lock.
Node VM с DOM doubles проверяет показ и удаление черновика, сохранение выдержек,
error/EOF и защиту от поздних событий. Это не browser E2E.
Первый общий прогон из другого каталога не нашёл datasets/validation.jsonl;
повтор из корня проекта прошёл. В sandbox pytest не смог записать cache;
это предупреждение не повлияло на результаты тестов.

Не проверены: live NDJSON текущей Ollama, время первого токена/полного ответа,
реальное прекращение inference после disconnect, proxy buffering, новый browser
rehearsal и видеозапись. Предыдущий generation-v1 относится к JSON-версии.
Улучшение воспринимаемой задержки — цель, а не измеренный результат.

## Дополнительная проверка на реальном стенде

После исходного прогона записано [короткое видео](video-short.md): настоящий
поток Ollama, черновик и финал в браузере, отмена, таймаут и восстановление.
Это отдельный демонстрационный прогон, не нагрузочный тест. Остановка inference
после disconnect и proxy buffering по-прежнему не проверены.
