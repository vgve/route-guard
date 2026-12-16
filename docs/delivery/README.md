# Материалы защиты RouteGuard

- [Презентация PowerPoint](routeguard-defense.pptx) — 12 редактируемых слайдов.
- [Презентация PDF](routeguard-defense.pdf) — экспорт из Keynote, те же 12 слайдов.
- [Видео без звука](routeguard-demo-silent.mp4) — 6:40, актуальные PDF и Ollama.
- [Текст к видео с таймингом](speech-video.md) — произнести самостоятельно.
- [Заметки к слайдам](speaker-notes.md) — отдельный вариант выступления по презентации.
- [Текст слайдов](slides.md) — для просмотра и поиска в GitHub.

Видео и выступление по слайдам — два варианта демонстрации. Если на защиту
отведено 5–7 минут, не читать оба текста подряд: выбрать видео с собственным
комментарием либо слайды с короткими фрагментами демо.

## Что в материалах

Три реальных источника, server-side ACL, LangGraph clarification/retry,
индексация текста из PDF, локальный ответ Ollama с provenance.
В видео показана настоящая приостановка Ollama на время запроса и восстановление.
SQL transient для retry явно помечен как demo fault injection.

Качество и нагрузка v1 — **исторический baseline без генерации**, не результаты
нового LLM benchmark. Offline v1 не доказывает полную изоляцию машины.
Новая версия не называется GraphRAG или multi-agent системой.

Презентация использует media/master/layout приложенного шаблона OTUS.
Его SHA-256 записан в `presentation-build.json`. Служебные примеры и заметки
исходного шаблона исключены. Использован установленный Arial, шрифты не скачивались.
Персональные данные автора и субъективная самооценка не выдумывались.

## Воспроизведение

```bash
uv run --frozen python -m knowledge_platform.build_defense \
  --template "/path/to/OTUS-template.pptx" --output artifacts/defense-next
```

Генератор требует новый output-каталог. PDF получен открытием PPTX и экспортом
в установленном Keynote; визуально просмотрены все 12 страниц.
Запись видео: [runbook](../runbooks/record-demo.md).
Проверки: [delivery-v4](../reports/delivery-v4.md).
