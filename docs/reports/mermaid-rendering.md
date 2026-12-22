# Визуальная проверка Mermaid

Проверены README.md и все Markdown-файлы docs/architecture/diagrams.
Исходно найдено 15 блоков, после удаления повторов — 13 уникальных диаграмм.

Метод: Mermaid 11.12.2, локальный headless Google Chrome через Playwright,
сохранение SVG и PNG, визуальный просмотр контактных листов всех схем и
отдельного повторного рендера исправленного C4 Container.

Результат: 13/13 успешно отрендерены, ошибок синтаксиса нет.
Удалены повторные sequence diagrams генерации и отмены в router-details.md.
Убраны дубли стрелок и наложения подписей C4 Container; транспортные связи
UI/API и API/Ollama представлены двунаправленными стрелками.
Схема отмены получила отдельный заголовок.

Проверены: README flowchart, C4 Context, Container, Components, class diagram,
Deployment, SQL/clarification/retry sequences, ER, knowledge graph,
PDF streaming и cancellation sequences. Заметной обрезки подписей в итоговом
рендере не обнаружено. Большие схемы Components и PDF sequence рекомендуется
открывать отдельно в SVG, поскольку уменьшение до ширины страницы уменьшает шрифт.

Это проверка конкретной версии Mermaid в Chrome. Встроенный рендер GitHub,
GitLab и других Markdown-просмотрщиков отдельно не проверялся.
