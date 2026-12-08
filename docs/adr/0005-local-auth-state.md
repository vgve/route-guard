# ADR-0005: Серверные demo sessions и краткоживущее состояние

- Статус: Accepted for prototype; SQL HTTP integration verified 2026-12-08
- Дата: 2026-12-08
- Требования: AUTH-01/02, FLOW-02, SEC-03.

| Вариант | Плюсы | Минусы |
| --- | --- | --- |
| **Opaque bearer sessions в памяти, пароли из environment** | Без отдельного сервиса; немедленный logout; роль только на сервере | Один процесс, потеря sessions при restart; env secrets доступны владельцу процесса |
| Self-hosted OIDC | Стандартная federation, MFA | Дополнительный IdP, настройка, память |
| Signed JWT | Stateless API | Отзыв и безопасное управление ключами сложнее |
| mTLS identities | Сильная идентификация клиента | Сертификаты неудобны для browser demo |

Token генерируется secrets, в памяти хранится SHA-256 token, TTL 30 минут,
не более 128 активных sessions. Пользователь → роль задано сервером.
Пароли не имеют defaults, минимум 12 символов; одинаковые запрещены.
Сравнение фиксированных SHA-256 digest через compare_digest; это сравнение
runtime env secrets, не схема хранения password database.

Clarification: opaque ID, owner, исходный уже замаскированный query, candidates,
монотонный deadline. До 128 entries, TTL 300 s, single-use, atomic consume.
После выбора всегда повторить authorization. Текст только в RAM до expiry;
expiry удаляется при следующем обращении, процесса очистки нет.
Browser должен держать token только в памяти, не localStorage.
HTTP допустим только на loopback учебного стенда; production потребует TLS/SSO.

Проверки: неверные credentials, expiration, logout, чужое/повторное clarification,
role spoofing, отказ после выбора запрещённого route — PASS (unit/HTTP scope
указан в security report). Login ограничен 10 попытками/минуту на весь процесс.
