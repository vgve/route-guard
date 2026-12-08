# Проверки первого этапа

Дата: 2026-12-08. Проверка выполнена на локальном компьютере при создании репозитория.

| Проверка | Результат |
| --- | --- |
| Python syntax через ast.parse, 2 файла | PASS, Python 3.14.7 |
| pyproject.toml через tomllib | PASS |
| Локальные ссылки Markdown | PASS |
| YAML syntax через Ruby YAML | PASS |
| Состав Compose: postgres, neo4j, qdrant | PASS |
| Все опубликованные порты привязаны к 127.0.0.1 | PASS |
| .env, data/ и models/ исключены через .gitignore | PASS |
| Git-репозиторий | Инициализирован, ветка main, без коммитов и remote |
| Compose semantic validation и runtime | NOT RUN: docker не найден в PATH |
| FastAPI HTTP smoke test | NOT RUN: FastAPI и uv не установлены в доступном окружении |
| Визуальная проверка Mermaid | NOT RUN: требуется renderer Markdown/Mermaid |

Colima также не найден в PATH. Зависимости и контейнерные инструменты не
устанавливались. YAML parsing не заменяет `docker compose config`, а Python
syntax check не подтверждает runtime-совместимость зависимостей.

Следующая проверка: установить инструменты по runbook, разрешить и зафиксировать
зависимости, проверить Compose, запустить API и выполнить HTTP smoke test.
