# Проверка потокового ответа

## Автоматические тесты без подключения к Ollama и базам данных

| Проверка | Результат |
| --- | --- |
| pytest tests -q из корня проекта | 48 passed, 14 skipped, 18 subtests passed |
| node --test tests/test_streaming_ui.cjs | 8 passed |
| Ruff для изменённых Python-модулей и теста | PASS |
| git diff --check после внедрения | PASS |

Protocol doubles проверяют fragmented NDJSON/UTF-8, неполные escapes,
поток до завершения, некорректные citations, truncation, oversized data,
SSE/JSON compatibility, trace ID и отмену workflow с освобождением lock.
Node VM с DOM doubles проверяет показ и удаление черновика, сохранение выдержек,
error/EOF и защиту от поздних событий. Это не browser E2E.

## Проверка в браузере

[На стенде с Ollama](video-educational.md) проверены рост черновика, финальная ссылка, таймаут и восстановление. Время первого токена, буферизацию прокси и остановку вычислений после отключения клиента отдельно не измеряли.

## Читаемые выдержки и технические подробности

Тесты интерфейса проверяют сохранение видимых карточек при unavailable,
insufficient_context и обрыве, очистку при отмене, вывод текста без HTML
и читаемые результаты SQL/графа.
