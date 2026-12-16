# Браузерный прогон и запись

`knowledge_platform.record_demo` запускает изолированный Chrome context для
каждой главы. Используются настоящий UI, encoder, базы и observability.
Слайды с результатами читают фактические JSON reports. Подмена API отсутствует.
Актуальная версия v4 записывается **без звука**, текст выступления сохраняется
отдельно. Историческая v2 использует синтетическую Milena.
Запись автоматически смонтирована по главам, а не является непрерывной ручной работой.

## Окружение

Нужны подготовленный стенд на `:8000`, Jaeger/Grafana, свободный порт `:8001`,
Google Chrome, FFmpeg/ffprobe, macOS `sips`, dependency group `demo`
и Playwright recording encoder. Инструменты уже установлены.
Первоначальная установка дополнительных инструментов на другой машине требует
согласования с владельцем.

```bash
# Сначала проверить PID именно своего локального Ollama, не использовать старый PID:
lsof -nP -iTCP:11434 -sTCP:LISTEN
# Задать OLLAMA_PID по свежему выводу. Процесс будет временно приостановлен.
uv run --frozen --group demo --env-file .env python -m knowledge_platform.record_demo --silent --pause-ollama-pid "$OLLAMA_PID" --output artifacts/rehearsal-next
uv run --frozen --group demo --env-file .env python -m knowledge_platform.record_demo --record --silent --pause-ollama-pid "$OLLAMA_PID" --output artifacts/video-next
```

Output должен быть новым каталогом. Скрипт сам запускает и останавливает
отдельный demo API `:8001` с одним искусственным transient failure.
Основной API не перезапускается.
Он должен работать с `ENABLE_GENERATION=1`, настоящей Ollama и PDF-индексом.
В сцене fallback процесс Ollama получает SIGSTOP, приложение реально ждёт
30-секундный deadline и возвращает PDF-выдержки; затем `finally` выполняет SIGCONT.
После возобновления проверяется настоящая генерация.
Не запускать параллельно запросы/тесты. Если весь recorder принудительно убит
до finally, вручную выполнить `kill -CONT "$OLLAMA_PID"` после проверки PID.

## Артефакты

- `checks.json`: фактически пройденные UI-сценарии и retry trace ID.
- `<chapter>.png`: контрольные screenshots.
- `<chapter>.txt` и `speech.md`: текст, который нужно произнести самостоятельно.
- `.aiff` создаётся только в режиме с синтетической озвучкой, **не при `--silent`**.
- `raw/`: оригинальные browser recordings; `<chapter>.mp4`: смонтированные главы.
- `secure-router-demo.mp4`: итоговое видео, H.264, 1280×900; `--silent` не содержит audio stream.
- `video-metadata.json`: проверенные duration/streams.

Raw recordings сохраняются. Captured UI actions не ускоряются; главы имеют
фиксированную длительность, паузы дают время прочитать результат.
Перед финальным монтажом проверяется, что действия помещаются в главу,
а для режима с озвучкой — что она не обрезана. После монтажа проверяются
длительность 5–7 минут и состав потоков: только video для `--silent`.

Пароли читаются из окружения и вводятся в masked inputs; состояние браузера
не экспортируется. Исключения Playwright не печатаются целиком: они могут
включать аргументы `fill`. Network headers и тела login не записываются.

## Реальный прогон

Актуальная v4: 10 сцен, включая PDF ingestion / Ollama answer и её реальную
недоступность по timeout. Материалы для скачивания:
[docs/delivery](../delivery/README.md). Историческая v2 описана ниже.

`artifacts/rehearsal-v1/checks.json`: все 9 сцен PASS, включая SQL/data ACL,
vector result, graph paths, clarification/resume, forbidden selection, OOS,
две попытки в Jaeger и открытие provisioned Grafana dashboard.
Screenshot SQL и retry trace просмотрены.

Первая подготовка записи (`video-v1`) остановлена до записи browser:
последняя озвучка длилась 23.21 s при слоте 24 s и требуемом запасе 1 s.
Слот увеличен до 26 s; повторный запуск использует новый каталог.

## Готовая запись

`artifacts/video-v2/secure-router-demo.mp4` создан успешно: **392.02 s (6:32)**,
около 8.6 MiB, H.264/AAC, 1280×900. Все 9 сцен PASS.
FFmpeg полностью декодировал файл без ошибок (повторная проверка с `-xerror`).
Точный размер: 9 031 767 bytes. Просмотрены кадры всех девяти глав:
10, 50, 90, 140, 180, 230, 290, 330, 380 s;
`artifacts/video-v2/review-contact-sheet.jpg`.
На 290 s видна реальная Jaeger trace с двумя execute_handler и bounded_retry.
Открытых credentials в просмотренных кадрах нет; проверены masked inputs
и очистка пароля после входа. В 18 текстовых артефактах записи совпадений
с секретами окружения не найдено. Покадровый аудит всего видео не выполнялся.
Полное ручное прослушивание озвучки не выполнялось.
Видео и evidence локальные, git-ignored; для сдачи MP4 нужно передать отдельно.
