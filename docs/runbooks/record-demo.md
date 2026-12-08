# Браузерный прогон и запись

`knowledge_platform.record_demo` запускает изолированный Chrome context для
каждой главы. Используются настоящий UI, encoder, базы и observability.
Слайды с результатами читают фактические JSON reports. Подмена API отсутствует.
Озвучка синтетическая: macOS Milena. Запись автоматически смонтирована по главам,
а не является непрерывной ручной работой пользователя.

## Окружение

Нужны подготовленный стенд на `:8000`, Jaeger/Grafana, свободный порт `:8001`,
Google Chrome, FFmpeg/ffprobe, macOS `say`/`sips`, dependency group `demo`
и Playwright recording encoder. Инструменты уже установлены.
Первоначальная установка дополнительных инструментов на другой машине требует
согласования с владельцем.

```bash
uv run --frozen --group demo --env-file .env python -m knowledge_platform.record_demo --output artifacts/rehearsal-next
uv run --frozen --group demo --env-file .env python -m knowledge_platform.record_demo --record --output artifacts/video-next
```

Output должен быть новым каталогом. Скрипт сам запускает и останавливает
отдельный demo API `:8001` с одним искусственным transient failure.
Основной API не перезапускается.

## Артефакты

- `checks.json`: фактически пройденные UI-сценарии и retry trace ID.
- `<chapter>.png`: контрольные screenshots.
- `<chapter>.txt`/`.aiff`: текст и синтетическая озвучка.
- `raw/`: оригинальные browser recordings; `<chapter>.mp4`: смонтированные главы.
- `secure-router-demo.mp4`: итоговое видео, H.264/AAC, 1280×900.
- `video-metadata.json`: проверенные duration/streams.

Raw recordings сохраняются. Captured UI actions не ускоряются; главы имеют
фиксированную длительность, паузы дают время прочитать результат.
Перед финальным монтажом проверяется, что действия помещаются в главу,
а озвучка не обрезана. После монтажа проверяются длительность 5–7 минут
и наличие видео- и аудиопотока.

Пароли читаются из окружения и вводятся в masked inputs; состояние браузера
не экспортируется. Исключения Playwright не печатаются целиком: они могут
включать аргументы `fill`. Network headers и тела login не записываются.

## Реальный прогон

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
