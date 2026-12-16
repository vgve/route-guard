"use strict";
let token = null;
let pending = null;
const element = (id) => document.getElementById(id);
fetch("/api/info").then((response) => response.json()).then((data) => {
  element("demo-mode").textContent = data.demo_mode
    ? "DEMO MODE: возможна явно настроенная имитация временного сбоя."
    : "";
  element("generation-mode").textContent = data.generation_enabled
    ? "Локальная LLM включена: ответ по лучшей PDF-выдержке. Сверяйте его с источником."
    : "Режим без генерации: только результаты поиска.";
}).catch(() => {});
const messages = {
  ok: "Запрос выполнен",
  clarify: "Выберите маршрут или уточните текст запроса",
  not_found: "Доступные данные не найдены",
  unsupported: "Запрос не поддерживается",
  forbidden: "Недостаточно прав",
  unauthenticated: "Войдите в систему",
  invalid_input: "Проверьте запрос или начните новое уточнение",
  source_unavailable: "Источник временно недоступен",
  not_implemented: "Обработчик ещё не реализован",
  not_configured: "Runtime не настроен",
  busy: "Стенд занят. Повторите запрос позже",
  controlled_error: "Не удалось выполнить запрос",
};

async function post(path, body) {
  const response = await fetch(path, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    body: JSON.stringify(body),
    cache: "no-store",
  });
  return { code: response.status, data: await response.json() };
}

function clearResult() {
  pending = null;
  element("choices").replaceChildren();
  element("result").textContent = "";
  element("status").textContent = "";
  element("trace").textContent = "";
  element("answer").textContent = "";
  element("citations").textContent = "";
}

async function query(body) {
  element("answer").textContent = "";
  element("citations").textContent = "";
  element("status").textContent = "Выполняется…";
  element("choices").replaceChildren();
  try {
    const { data } = await post("/api/query", body);
    pending = data.clarification_id || null;
    element("status").textContent = messages[data.status] || "Запрос отклонён";
    element("result").textContent = JSON.stringify(data, null, 2);
    if (data.generation) {
      element("answer").textContent = data.generation.status === "ok"
        ? data.generation.text
        : "Ответ модели не получен или сведений недостаточно. Доступны исходные выдержки ниже.";
      element("citations").textContent = (data.generation.citations || [])
        .map((source) => `[${source.label}] ${source.file}, стр. ${source.page}`).join("; ");
    }
    element("trace").textContent = data.trace_id ? `Trace ID для администратора: ${data.trace_id}` : "";
    for (const route of data.candidates || []) {
      const button = document.createElement("button");
      button.textContent = route;
      button.addEventListener("click", () => {
        const id = pending;
        pending = null;
        query({ clarification_id: id, selected_route: route });
      }, { once: true });
      element("choices").append(button);
    }
  } catch {
    element("status").textContent = "API недоступен";
  }
}

element("login").addEventListener("submit", async (event) => {
  event.preventDefault();
  clearResult();
  if (token) await post("/api/logout", {}).catch(() => {});
  token = null;
  element("identity").textContent = "Вход не выполнен";
  try {
    const { data } = await post("/api/login", {
      username: element("username").value,
      password: element("password").value,
    });
    element("password").value = "";
    token = data.access_token || null;
    element("identity").textContent = token
      ? `Выполнен вход: ${element("username").value}`
      : "Вход отклонён. Проверьте пароль и готовность стенда.";
  } catch {
    element("password").value = "";
    element("identity").textContent = "API недоступен";
  }
});

element("logout").addEventListener("click", async () => {
  await post("/api/logout", {}).catch(() => {});
  token = null;
  element("identity").textContent = "Вход не выполнен";
  clearResult();
});

element("query-form").addEventListener("submit", (event) => {
  event.preventDefault();
  const body = { query: element("query").value };
  if (pending) body.clarification_id = pending;
  pending = null;
  query(body);
});
