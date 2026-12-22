"use strict";
let token = null;
let pending = null;
let activeQuery = null;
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

// Treat all document text as text, never as HTML or an untrusted URL.
function renderSources(items = []) {
  element("sources").replaceChildren();
  element("sources-panel").hidden = items.length === 0;
  element("sources-title").textContent = items.some((item) => typeof item.text === "string")
    ? "Найденные фрагменты документов" : "Результаты поиска";
  const statuses = { new: "Новая", open: "Открыта", in_progress: "В работе", closed: "Закрыта", done: "Выполнена" };
  for (const item of items) {
    const card = document.createElement("article");
    card.className = "source-card";
    const title = document.createElement("h3");
    title.textContent = item.title || (item.equipment_id ? `Заявка ${item.id}` : item.id) || "Найденный документ";
    card.append(title);
    const text = document.createElement("p");
    if (typeof item.text === "string") {
      text.textContent = item.text;
    } else if (item.equipment_id) {
      text.textContent = `Статус: ${statuses[item.status] || item.status}. Оборудование: ${item.equipment_id}.`;
    } else if (item.path) {
      text.textContent = `Связан с оборудованием: ${item.path[0]?.id || "—"}.`;
    }
    card.append(text);
    const source = document.createElement("p");
    source.className = "source-reference";
    source.textContent = item.source?.format === "pdf"
      ? `${item.source.file}, стр. ${item.source.page}`
      : `Источник: ${item.source?.system || "поиск"}${item.source?.id ? ` · ${item.source.id}` : ""}`;
    card.append(source);
    element("sources").append(card);
  }
}

function clearResult() {
  if (activeQuery) activeQuery.abort();
  activeQuery = null;
  element("draft-status").textContent = "";
  pending = null;
  renderSources();
  element("answer-panel").hidden = true;
  element("technical-details").open = false;
  element("choices").replaceChildren();
  element("result").textContent = "";
  element("status").textContent = "";
  element("trace").textContent = "";
  element("answer").textContent = "";
  element("citations").textContent = "";
}

async function streamQuery(body, signal, onEvent) {
  const response = await fetch("/api/query", {
    method: "POST",
    headers: {
      "Content-Type": "application/json", Accept: "text/event-stream",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    body: JSON.stringify(body), cache: "no-store", signal,
  });
  if (!response.headers.get("content-type")?.includes("text/event-stream")) {
    return await response.json();
  }
  const reader = response.body.getReader();
  const decoder = new TextDecoder("utf-8", { fatal: true });
  let buffer = "";
  try {
    while (true) {
      const { value, done } = await reader.read();
      buffer += decoder.decode(value, { stream: !done });
      let boundary;
      while ((boundary = buffer.indexOf("\n\n")) !== -1) {
        const frame = buffer.slice(0, boundary);
        buffer = buffer.slice(boundary + 2);
        let event = "message";
        const lines = [];
        for (const line of frame.split("\n")) {
          if (line.startsWith("event:")) event = line.slice(6).trim();
          if (line.startsWith("data:")) lines.push(line.slice(5).trimStart());
        }
        if (!lines.length) continue;
        const data = JSON.parse(lines.join("\n"));
        if (event === "done") return data;
        if (event === "error") throw new Error("stream_failed");
        onEvent(event, data);
      }
      if (buffer.length > 262144) throw new Error("stream_too_large");
      if (done) throw new Error("stream_incomplete");
    }
  } finally {
    await reader.cancel().catch(() => {});
    reader.releaseLock();
  }
}

async function query(body) {
  clearResult();
  const controller = new AbortController();
  activeQuery = controller;
  element("answer").textContent = "";
  element("citations").textContent = "";
  element("status").textContent = "Выполняется…";
  element("choices").replaceChildren();
  try {
    const data = await streamQuery(body, controller.signal, (event, update) => {
      if (activeQuery !== controller) return;
      if (event === "sources") {
        renderSources(update.items);
        element("answer-panel").hidden = false;
        element("result").textContent = JSON.stringify(update, null, 2);
        element("status").textContent = "Источники найдены. Генерируется ответ…";
      } else if (event === "delta") {
        element("draft-status").textContent = "Непроверенный черновик — ожидается проверка ответа и ссылок.";
        element("answer").textContent += update.text;
      }
    });
    if (activeQuery !== controller) return;
    element("draft-status").textContent = "";
    element("answer").textContent = "";
    pending = data.clarification_id || null;
    element("status").textContent = messages[data.status] || "Запрос отклонён";
    element("result").textContent = JSON.stringify(data, null, 2);
    renderSources(data.items);
    element("answer-panel").hidden = !data.generation;
    if (data.generation) {
      element("answer").textContent = data.generation.status === "ok"
        ? data.generation.text
        : "Проверенный ответ модели недоступен. Показываем найденные фрагменты документов ниже.";
      element("status").textContent = data.generation.status === "ok"
        ? "Ответ готов. Сверьте его с источником."
        : "Поиск выполнен. Доступны исходные документы.";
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
    if (activeQuery !== controller) return;
    element("draft-status").textContent = "";
    element("answer").textContent = "";
    element("citations").textContent = "";
    element("answer-panel").hidden = true;
    element("status").textContent = "Ответ не завершён. Черновик удалён; найденные выдержки сохранены ниже.";
  } finally {
    if (activeQuery === controller) activeQuery = null;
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
  clearResult();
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
