"""Five-case educational recording; real UI, source data and Ollama only.

Recording overlays affect only the capture browser. Application files, rights,
SSE timing and source data are never changed. All retiming is in the edit.
"""

import argparse
import asyncio
import json
import math
import os
import shutil
import signal
import subprocess
import sys
import time
import traceback
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx
from PIL import Image, ImageDraw, ImageFont
from playwright.async_api import async_playwright, expect

BASE = "http://127.0.0.1:8000"
WIDTH, HEIGHT = 1600, 1120
FONT = "/System/Library/Fonts/Supplemental/Arial.ttf"
BOLD = "/System/Library/Fonts/Supplemental/Arial Bold.ttf"
QUESTIONS = {
    "sql": "Какой статус заявки ТО-104?",
    "pdf": "Как очистить фильтр?",
    "graph": "Какие регламенты относятся к модели X?",
}
CASES = [
    ("case1", "1 · Оператор: статус заявки", ["Оператор · Статус заявки", "Узнаём, что с ТО-104", "Смотрим статус и источник"]),
    ("case2", "2 · Оператор: PDF и потоковый ответ", ["Оператор · Инструкция", "Как очистить фильтр?", "От найденного текста к готовому ответу"]),
    ("case3", "3 · Оператор: ожидаемый отказ", ["Оператор · Регламенты", "Проверяем границу доступа", "Ожидаем понятный отказ"]),
    ("case6", "6 · Смена пользователя и регламенты", ["Оператор → Инженер", "Выходим и входим под другой ролью", "Повторяем вопрос о регламентах модели X"]),
    ("case7", "7 · Ollama не отвечает", ["Ollama дала сбой.", "Как ответит система без работающей LLM?", "Инженер · Ищем инструкцию"]),
]
SPEECH = {
    "case1": "Вхожу как оператор и спрашиваю о заявке. В базе она имеет статус «В работе». Это запись PostgreSQL, а не ответ модели. В JSON видны запись, источник и направление запроса.",
    "case2": "Сначала поиск находит доступные PDF-выдержки. Затем модель формулирует ответ по лучшему фрагменту. Текст приходит частями и помечен как непроверенный черновик. После завершения проверяются формат и ссылки. Это не гарантия истинности: итог нужно сверить с исходной инструкцией. SSE позволяет раньше начать чтение, но не ускоряет вычисления модели.",
    "case3": "Направление распознано, но оператору оно недоступно. Сервер отказывает до чтения графовой базы. Поэтому здесь нет карточек источников. Это ожидаемая работа прав.",
    "case6": "Я явно выхожу из operator и вхожу engineer. Тот же запрос теперь разрешён. Графовая база возвращает документы, связанные с моделью X. Модель не генерирует этот список; JSON показывает сами связи.",
    "case7": "Модель не сформулировала ответ, но поиск сработал. Найденный текст можно прочитать без LLM. В карточках остаются документ и номер страницы. В JSON поиск успешен, а генерация недоступна. Выдержки доступны на текущей странице — это не архив истории запросов. После демонстрации Ollama восстановлена и проверена реальным запросом.",
}


def save(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")


def run(args):
    subprocess.run(args, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def probe(path):
    return json.loads(subprocess.check_output([
        "ffprobe", "-v", "error", "-show_format", "-show_streams", "-of", "json", str(path),
    ]))


async def preflight(out):
    checks = []
    async with httpx.AsyncClient(trust_env=False, timeout=45) as client:
        info = (await client.get(BASE + "/api/info")).json()
        assert info == {"demo_mode": False, "generation_enabled": True}
        for role, kinds in [("operator", ["sql", "pdf", "graph"]), ("engineer", ["graph"])]:
            token = (await client.post(BASE + "/api/login", json={
                "username": role, "password": os.environ[role.upper() + "_PASSWORD"],
            })).json()["access_token"]
            headers = {"Authorization": "Bearer " + token}
            try:
                for kind in kinds:
                    data = (await client.post(BASE + "/api/query", headers=headers,
                                              json={"query": QUESTIONS[kind]})).json()
                    if role == "operator" and kind == "graph":
                        assert data["status"] == "forbidden" and not data.get("items")
                    else:
                        assert data["status"] == "ok" and data["items"]
                    if kind == "sql":
                        assert data["items"][0]["status"] == "in_progress"
                        assert "generation" not in data
                    if kind == "pdf":
                        assert data["generation"]["status"] == "ok"
                        assert data["items"][0]["source"]["file"] == "DOC-001.pdf"
                        assert data["items"][0]["source"]["page"] == 1
                        assert "ENGINEER_ONLY_SENTINEL" not in json.dumps(data)
                    if role == "engineer":
                        assert [i["id"] for i in data["items"]] == [f"DOC-{i:03}" for i in range(1, 5)]
                        assert "generation" not in data
                    checks.append({"role": role, "kind": kind, "result": data})
            finally:
                await client.post(BASE + "/api/logout", headers=headers)
    save(out / "preflight.json", checks)
    print("PREFLIGHT PASS: real SQL, PDF generation, operator refusal, engineer graph", flush=True)


def current_ollama():
    pids = subprocess.check_output([
        "lsof", "-t", "-nP", "-iTCP:11434", "-sTCP:LISTEN",
    ], text=True).split()
    assert len(set(pids)) == 1
    pid = int(pids[0])
    command = subprocess.check_output(["ps", "-p", str(pid), "-o", "comm="], text=True).strip()
    uid = subprocess.check_output(["ps", "-p", str(pid), "-o", "uid="], text=True).strip()
    assert Path(command).name == "ollama" and int(uid) == os.getuid()
    fingerprint = subprocess.check_output(["ps", "-p", str(pid), "-o", "lstart="], text=True).strip()
    return pid, fingerprint


def resume_ollama(pid, fingerprint):
    actual = subprocess.check_output(["ps", "-p", str(pid), "-o", "lstart="], text=True).strip()
    assert actual == fingerprint
    os.kill(pid, signal.SIGCONT)


POINTER = """() => {
  const style = document.createElement('style');
  style.textContent = '@keyframes captureTick{0%,100%{opacity:.45}50%{opacity:.8}}';
  document.head.append(style);
  const p = document.createElement('div'); p.id='capture-pointer';
  p.style='position:fixed;left:1400px;top:130px;z-index:999999;pointer-events:none;width:40px;height:48px';
  p.innerHTML='<svg width="44" height="52" viewBox="0 0 44 52"><circle cx="20" cy="20" r="18" fill="none" stroke="#d79800" stroke-width="2" opacity=".8"/><path d="M17 12 L17 36 L23 30 L28 41 L33 38 L27 28 L36 28 Z" fill="white" stroke="#172335" stroke-width="2"/></svg>';
  document.body.append(p);
  document.addEventListener('mousemove', e=>{p.style.left=(e.clientX-17)+'px';p.style.top=(e.clientY-12)+'px'});
  document.addEventListener('mousedown', ()=>p.animate([{filter:'drop-shadow(0 0 1px #e59b00)'},{filter:'drop-shadow(0 0 12px #e59b00)'},{filter:'none'}],500));
  const tick=document.createElement('div');
  tick.style='position:fixed;bottom:6px;right:8px;width:4px;height:4px;border-radius:50%;background:#98a6b8;animation:captureTick 1s infinite;pointer-events:none';
  document.body.append(tick);
  window.captureEvents=[];
  let last='';
  new MutationObserver(()=>{
    const status=document.getElementById('status').textContent;
    const draft=document.getElementById('draft-status').textContent;
    const answer=document.getElementById('answer').textContent;
    const key=JSON.stringify([status,draft,answer]);
    if(key===last)return;last=key;
    const box=document.getElementById('answer-panel').getBoundingClientRect();
    window.captureEvents.push({t:performance.now(),status,draft,answer,length:answer.length,
      answer_top:box.top,answer_bottom:box.bottom,scroll:scrollY});
  }).observe(document.getElementById('response-area'),{subtree:true,childList:true,characterData:true});
}"""


class Capture:
    def __init__(self, out, only_case7=False):
        self.out = out
        self.only_case7 = only_case7
        self.marks, self.chapters, self.edits, self.checks = [], [], [], []

    def mark(self, caption, event=None):
        self.marks.append({"t": time.monotonic(), "caption": caption, "event": event})

    async def hold(self, seconds=3):
        await self.page.wait_for_timeout(seconds * 1000)

    async def park(self):
        await self.page.mouse.move(1400, 150, steps=30)

    async def click(self, selector):
        locator = self.page.locator(selector)
        box = await locator.bounding_box()
        assert box and box["y"] >= 0 and box["y"] + box["height"] <= HEIGHT
        await self.page.mouse.move(box["x"] + box["width"] / 2,
                                   box["y"] + box["height"] / 2, steps=25)
        await self.hold(.4)
        await self.page.mouse.click(box["x"] + box["width"] / 2,
                                    box["y"] + box["height"] / 2)
        await self.hold(.4)
        await self.park()

    async def scroll(self, target, speed=155):
        await self.park()
        await self.page.evaluate("""async ({target,speed})=>{
          const from=scrollY, to=Math.min(Math.max(0,target),document.documentElement.scrollHeight-innerHeight);
          const distance=to-from, duration=Math.max(300,Math.abs(distance)/speed*1000);
          await new Promise(resolve=>{const start=performance.now();function frame(now){
            const p=Math.min(1,(now-start)/duration);
            // Smoothstep is continuous, with gentle acceleration and deceleration.
            const smooth=p*p*(3-2*p);
            scrollTo(0,from+distance*smooth);if(p<1)requestAnimationFrame(frame);else resolve();
          }requestAnimationFrame(frame)});
        }""", {"target": target, "speed": speed})

    async def focus(self, selector, top=140):
        target = await self.page.locator(selector).evaluate("(e,top)=>e.getBoundingClientRect().top+scrollY-top", top)
        await self.scroll(target)

    async def login(self, role):
        self.mark("Вход: " + role + " · пароль скрыт и очищается после входа")
        await self.click("#username")
        await self.hold(.6)
        await self.page.locator("#username").select_option(role)
        await self.page.keyboard.press("Escape")
        await self.hold(1)
        assert await self.page.locator("#username").input_value() == role
        await self.click("#password")
        await self.page.locator("#password").fill(os.environ[role.upper() + "_PASSWORD"])
        await self.hold(1)
        await self.click("#login button:not([type])")
        await expect(self.page.locator("#identity")).to_have_text("Выполнен вход: " + role)
        await expect(self.page.locator("#password")).to_have_value("")
        await self.hold(3)

    async def question(self, kind, role):
        self.mark(role + " · " + QUESTIONS[kind], "question")
        await self.scroll(0)
        await self.hold(3)
        await self.click("#query")
        await self.page.locator("#query").fill("")
        await self.page.locator("#query").press_sequentially(QUESTIONS[kind], delay=85)
        await self.park()
        await self.hold(3)
        # The top was shown first. Reframe BEFORE submission, retaining the full question.
        await self.scroll(350)
        await self.hold(1)

    async def submit(self, kind, expected="ok", failure=False):
        started = time.monotonic()
        self.mark("Запрос отправляется · наблюдаем результат", "submit")
        await self.click("#query-form button")
        if failure:
            await expect(self.page.locator("#status")).to_contain_text("Источники найдены", timeout=45000)
            self.mark("Источники найдены · Ollama временно приостановлена")
            await self.hold(4)
            cut_start = time.monotonic()
        await expect(self.page.locator("#trace")).not_to_be_empty(timeout=45000)
        done = time.monotonic()
        if failure:
            self.edits.append({"start": cut_start, "end": done - .6, "rate": 0})
            self.mark(f"Ожидание сокращено монтажом · запрос занял {done-started:.1f} с", "done")
        elif kind == "pdf":
            self.edits.append({"start": started, "end": done + .35, "rate": 12})
            self.mark("Обычная скорость · ответ готов; сверьте его с источником", "done")
        else:
            self.edits.append({"start": started, "end": done + .3, "rate": 3})
            self.mark("Обычная скорость · результат получен", "done")
        data = json.loads(await self.page.locator("#result").text_content())
        assert data["status"] == expected
        assert not await self.page.locator("#technical-details").evaluate("e=>e.open")
        if kind != "pdf":
            assert "generation" not in data
        elif failure:
            assert data["generation"]["status"] == "unavailable" and data["items"]
        else:
            assert data["generation"]["status"] == "ok"
        self.checks.append({"case": self.chapter, "result": data, "json_initially_closed": True,
                            "request_elapsed_seconds": done - started})
        await self.page.screenshot(path=str(self.out / f"{self.chapter}-result.png"))
        return data

    async def sources(self, data):
        if not data.get("items"):
            self.mark("Недостаточно прав · источник не запрашивался, карточек нет")
            await self.hold(6)
            return
        if data.get("generation"):
            good = data["generation"]["status"] == "ok"
            self.mark("Ответ модели: сверяем с исходной выдержкой" if good else
                      "Модель не сформулировала ответ · найденный текст доступен ниже")
            await self.focus("#answer-panel")
            await self.hold(7)
        cards = self.page.locator(".source-card")
        for i, item in enumerate(data["items"]):
            label = "PDF-выдержка, не ответ модели" if "text" in item else "Данные источника, без генерации LLM"
            self.mark(f"{label} · результат {i+1} из {len(data['items'])}", "source")
            await self.focus(f".source-card:nth-child({i+1})", 210)
            await self.hold(7 if "text" in item else 4)
            box = await cards.nth(i).bounding_box()
            assert box and box["y"] >= 0 and box["y"] + box["height"] <= HEIGHT
            source = item["source"]
            self.mark(f"Источник: {source['file']}, страница {source['page']}" if "file" in source else
                      f"Источник: {source['system']} · {source['id']}")
            await self.hold(3)
        self.checks[-1]["source_cards_fully_visible"] = len(data["items"])
        await self.page.screenshot(path=str(self.out / f"{self.chapter}-last-source.png"))

    async def technical(self):
        self.mark("Технические подробности · отдельно открываем JSON", "json_open")
        await self.focus("#technical-details summary", 160)
        await self.hold(2)
        await self.click("#technical-details summary")
        await self.hold(4)
        pre = self.page.locator("#result")
        top, height = await pre.evaluate("e=>[e.getBoundingClientRect().top+scrollY,e.offsetHeight]")
        text = await pre.text_content()
        lines = text.splitlines()
        # Full sequential coverage, overlapping screens; captions explain fields actually in view.
        y = await self.page.evaluate("scrollY")
        while True:
            self.mark("JSON: данные, источник и маршрут · это не скрытые рассуждения")
            await self.hold(4)
            bottom = await pre.evaluate("e=>e.getBoundingClientRect().bottom")
            if bottom <= HEIGHT - 30:
                break
            y += 650
            await self.scroll(y, 145)
        self.mark("Конец JSON · статус генерации и ссылки не гарантируют истинность ответа" if '"generation"' in text else
                  "Конец JSON · trace_id помогает найти запрос в диагностике")
        await self.hold(6)
        await self.page.screenshot(path=str(self.out / f"{self.chapter}-json-end.png"))
        self.checks[-1]["json"] = {"lines": len(lines), "height": height, "end_visible": True}
        # Deliberately faster return, still continuous and smooth; no unread content is skipped downwards.
        await self.scroll(top - 160, 270)
        await self.hold(1)
        await self.focus("#technical-details summary", 120)
        await self.click("#technical-details summary")
        self.mark("JSON закрыт · возвращаемся к началу страницы")
        await self.scroll(0, 260)
        await self.hold(2)

    async def recovery(self):
        async with httpx.AsyncClient(trust_env=False, timeout=45) as client:
            token = (await client.post(BASE + "/api/login", json={
                "username": "engineer", "password": os.environ["ENGINEER_PASSWORD"],
            })).json()["access_token"]
            headers = {"Authorization": "Bearer " + token}
            try:
                data = (await client.post(BASE + "/api/query", headers=headers,
                                          json={"query": QUESTIONS["pdf"]})).json()
                assert data["generation"]["status"] == "ok"
                save(self.out / "recovery.json", {"ollama_recovery": "PASS", "result": data})
            finally:
                await client.post(BASE + "/api/logout", headers=headers)

    async def record(self):
        async with async_playwright() as pw:
            browser = await pw.chromium.launch(channel="chrome", headless=True,
                env={k: os.environ[k] for k in ("PATH", "HOME", "TMPDIR") if k in os.environ})
            context = await browser.new_context(viewport={"width": WIDTH, "height": HEIGHT},
                locale="ru-RU", record_video_dir=str(self.out / "raw"),
                record_video_size={"width": WIDTH, "height": HEIGHT})
            self.origin = time.monotonic()
            self.page = await context.new_page()
            self.page.set_default_timeout(45000)
            try:
                await self.page.goto(BASE, wait_until="networkidle")
                await self.page.evaluate(POINTER)
                self.perf_origin = await self.page.evaluate("performance.now()")
                self.perf_wall = time.monotonic()
                await self.page.screenshot(path=str(self.out / "layout.png"))
                if self.only_case7:
                    # Genuine preparation of the engineer session for an independently filmed chapter.
                    # Login is before the chapter boundary; no result or stream is fabricated.
                    await self.login("engineer")
                for name, title, _card in (CASES[-1:] if self.only_case7 else CASES):
                    self.chapter = name
                    chapter = {"name": name, "title": title, "start": time.monotonic()}
                    self.chapters.append(chapter)
                    self.mark(title + " · сначала смотрим верх страницы", "case_start")
                    await self.scroll(0)
                    await self.hold(3)
                    print("RECORD " + name, flush=True)
                    if name == "case1":
                        await self.login("operator")
                        await self.question("sql", "operator")
                        data = await self.submit("sql")
                    elif name == "case2":
                        await self.question("pdf", "operator")
                        data = await self.submit("pdf")
                    elif name == "case3":
                        await self.question("graph", "operator")
                        data = await self.submit("graph", "forbidden")
                    elif name == "case6":
                        self.mark("Явно выходим из operator · прежний результат очищается", "logout")
                        await self.click("#logout")
                        await expect(self.page.locator("#identity")).to_have_text("Вход не выполнен")
                        await expect(self.page.locator("#result")).to_have_text("")
                        await self.hold(3)
                        await self.click("#query")
                        await self.page.locator("#query").fill("")
                        await self.login("engineer")
                        await self.question("graph", "engineer")
                        data = await self.submit("graph")
                    else:
                        await self.question("pdf", "engineer")
                        pid, fingerprint = current_ollama()
                        # Independent emergency resume survives a killed recorder; never acts on a reused PID.
                        watchdog = subprocess.Popen([sys.executable, "-c",
                            "import os,signal,subprocess,time,sys;time.sleep(40);"
                            "pid=int(sys.argv[1]);actual=subprocess.check_output(['ps','-p',str(pid),'-o','lstart='],text=True).strip();"
                            "os.kill(pid,signal.SIGCONT) if actual==sys.argv[2] else None",
                            str(pid), fingerprint], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                        self.mark("Контролируемая приостановка Ollama · поиск продолжает работать")
                        os.kill(pid, signal.SIGSTOP)
                        try:
                            data = await self.submit("pdf", failure=True)
                        finally:
                            resume_ollama(pid, fingerprint)
                            watchdog.terminate()
                            watchdog.wait(timeout=5)
                        await self.recovery()
                    await self.sources(data)
                    await self.technical()
                    if name == "case7":
                        self.mark("Ollama восстановлена · отдельный контрольный PDF-запрос успешен")
                        await self.hold(4)
                    chapter["end"] = time.monotonic()
                    save(self.out / "checks.json", self.checks)
                    print("PASS " + name, flush=True)
                events = await self.page.evaluate("window.captureEvents")
                save(self.out / "stream-events.json", events)
                drafts = [e for e in events if e["draft"] and e["answer"]]
                if not self.only_case7:
                    assert len({e["length"] for e in drafts}) >= 3
                    assert all(e["answer_top"] >= 0 and e["answer_bottom"] <= HEIGHT for e in drafts)
                    save(self.out / "draft-check.json", {"distinct_lengths": len({e["length"] for e in drafts}),
                        "all_draft_frames_in_view": True, "first": drafts[0], "last": drafts[-1]})
                await self.hold(1)
            finally:
                end = time.monotonic()
                await context.close()
                raw = Path(await self.page.video.path())
                await browser.close()
                meta = probe(raw)
                duration = float(meta["format"]["duration"])
                offset = duration - (end - self.origin)
                save(self.out / "capture.json", {"raw": str(raw.resolve()), "origin": self.origin,
                    "raw_offset": offset, "duration": duration, "marks": self.marks,
                    "chapters": self.chapters, "edits": self.edits,
                    "perf_origin": self.perf_origin, "perf_wall": self.perf_wall})


def card_image(path, lines):
    img = Image.new("RGB", (1920, 1440), "#0B3D91")
    d = ImageDraw.Draw(img)
    d.text((120, 160), "RouteGuard", font=ImageFont.truetype(BOLD, 44), fill="#a9d5ff")
    for i, line in enumerate(lines):
        font = ImageFont.truetype(BOLD if i == 0 else FONT, 60 if i == 0 else 48)
        assert d.textbbox((0, 0), line, font=font)[2] < 1690
        d.text((120, 470 + i * 120), line, font=font, fill="white")
    img.save(path)


def caption_image(path, caption):
    img = Image.new("RGB", (1920, 96), "#0b2448")
    d = ImageDraw.Draw(img)
    font = ImageFont.truetype(FONT, 28)
    words, lines, line = caption.split(), [], ""
    for word in words:
        candidate = (line + " " + word).strip()
        if d.textlength(candidate, font=font) > 1810:
            lines.append(line)
            line = word
        else:
            line = candidate
    lines.append(line)
    assert len(lines) <= 2
    for i, line in enumerate(lines):
        d.text((44, 12 + 36 * i if len(lines) == 2 else 30), line, font=font, fill="white")
    img.save(path)


def stamp(seconds):
    value = round(seconds)
    return f"{value//60:02}:{value%60:02}"


def combine_takes(out, first, last):
    """Keep four complete chapters and replace only the interrupted failure chapter.

    Each chapter retains its own raw-file clock. No source frames are rewritten.
    The separate failure take is explicitly documented in the resulting manifest.
    """
    first_cap = json.loads((first / "capture.json").read_text())
    last_cap = json.loads((last / "capture.json").read_text())
    prefix = [c for c in first_cap["chapters"] if "end" in c and c["name"] != "case7"]
    assert [c["name"] for c in prefix] == ["case1", "case2", "case3", "case6"]
    assert len(last_cap["chapters"]) == 1 and last_cap["chapters"][0]["name"] == "case7"
    final_chapter = {**last_cap["chapters"][0], "capture": {
        k: last_cap[k] for k in ("raw", "origin", "raw_offset")
    }}
    assert "end" in final_chapter
    cap = {**first_cap, "chapters": [*prefix, final_chapter],
           "marks": [m for m in first_cap["marks"] if m["t"] < prefix[-1]["end"]]
                    + [m for m in last_cap["marks"] if m["t"] >= final_chapter["start"]],
           "edits": [e for e in first_cap["edits"] if e["end"] <= prefix[-1]["end"]]
                    + last_cap["edits"],
           "assembly": "Cases 1,2,3,6 are continuous; case 7 is a separately recorded real failure take."}
    # The actual draft is brief; slow the same recorded frames twelvefold for readability.
    for edit_rule in cap["edits"]:
        if edit_rule["rate"] == 8:
            edit_rule["rate"] = 12
    save(out / "capture.json", cap)
    first_checks = json.loads((first / "checks.json").read_text())
    last_checks = json.loads((last / "checks.json").read_text())
    checks = [c for c in first_checks if c["case"] != "case7"] + last_checks
    assert [c["case"] for c in checks] == ["case1", "case2", "case3", "case6", "case7"]
    save(out / "checks.json", checks)
    shutil.copy2(last / "recovery.json", out / "recovery.json")
    shutil.copy2(first / "preflight.json", out / "preflight.json")
    shutil.copy2(last / "preflight.json", out / "preflight-failure-take.json")
    for directory in (first, last):
        for screenshot in directory.glob("case*-*.png"):
            shutil.copy2(screenshot, out / screenshot.name)
    # Recover direct video evidence of growth even when a later capture interruption
    # prevented the original page's in-memory observer log from being flushed.
    draft_edit = next(e for e in cap["edits"] if e["rate"] == 12)
    raw_start = draft_edit["start"] - first_cap["origin"] + first_cap["raw_offset"]
    review = out / "draft-frames"
    review.mkdir(exist_ok=True)
    run(["ffmpeg", "-v", "error", "-y", "-ss", str(raw_start), "-t",
         str(draft_edit["end"] - draft_edit["start"] + .5), "-i", first_cap["raw"],
         "-vf", "fps=10", str(review / "frame-%03d.png")])
    observed = []
    for index, path in enumerate(sorted(review.glob("frame-*.png"))):
        image = Image.open(path).convert("RGB")
        badge = sum(1 for r, g, b in image.crop((390, 720, 1210, 765)).get_flattened_data()
                    if r > 235 and 225 < g < 250 and 175 < b < 215)
        if badge > 1000:
            ink = sum(1 for r, g, b in image.crop((390, 780, 1210, 880)).get_flattened_data()
                      if max(r, g, b) < 120)
            observed.append({"raw_time": raw_start + index / 10, "frame": path.name,
                             "draft_badge_pixels": badge, "answer_text_pixels": ink})
    assert len(observed) >= 3
    assert max(x["answer_text_pixels"] for x in observed) - min(x["answer_text_pixels"] for x in observed) > 500
    save(out / "draft-check.json", {"method": "Decoded real video frames; badge and increasing text area",
        "frames": observed, "playback_time_multiplier": 12,
        "note": "Final video still requires visual review; these counts do not validate answer truth."})
    print("COMBINE PASS: four complete chapters + separate case7; real draft frames recovered", flush=True)


def edit(out):
    cap = json.loads((out / "capture.json").read_text())
    recorded_checks = json.loads((out / "checks.json").read_text())
    failure_elapsed = next(c["request_elapsed_seconds"] for c in recorded_checks if c["case"] == "case7")
    assert len(cap["chapters"]) == 5 and all("end" in c for c in cap["chapters"])
    assert (out / "recovery.json").exists() and (out / "draft-check.json").exists()
    editdir = out / "edit"
    editdir.mkdir(exist_ok=True)
    timeline, jobs, order, segments = [], [], [], []

    def add_card(name, lines, seconds):
        png, clip = editdir / f"{name}.png", editdir / f"{name}.mp4"
        card_image(png, lines)
        args = ["ffmpeg", "-v", "error", "-y", "-loop", "1", "-i", str(png), "-t", str(seconds),
                "-vf", "fps=30", "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "19",
                "-threads", "2", "-pix_fmt", "yuv420p", str(clip)]
        jobs.append((args, clip))
        order.append(clip)

    add_card("intro", ["От вопроса до ответа с источником", "Заявка · PDF-инструкция · Права · Сбой модели",
                       "Учебные данные. Замедление всегда подписано."], 12)
    timeline.append({"name": "intro", "title": "Вступление", "start": 0, "duration": 12})
    cursor = 12.0
    for chapter, (_, _, lines) in zip(cap["chapters"], CASES, strict=True):
        source_capture = chapter.get("capture", cap)
        start = cursor
        add_card(chapter["name"] + "-title", lines, 6)
        cursor += 6
        a, b = chapter["start"], chapter["end"]
        cuts = sorted({a, b, *[m["t"] for m in cap["marks"] if a < m["t"] < b],
                       *[e[k] for e in cap["edits"] for k in ("start", "end") if a < e[k] < b]})
        for j, (left, right) in enumerate(zip(cuts[:-1], cuts[1:], strict=True)):
            mid = (left + right) / 2
            rate = next((e["rate"] for e in cap["edits"] if e["start"] <= mid < e["end"]), 1)
            if rate == 0 or right - left < .04:
                continue
            caption = next((m["caption"] for m in reversed(cap["marks"]) if m["t"] <= mid), "")
            if caption.startswith("JSON: данные"):
                caption = {
                    "case1": "JSON: in_progress — «В работе»; source — откуда пришли данные",
                    "case2": "JSON: items — найденные выдержки; source — документ и страница",
                    "case3": "JSON: forbidden — отказ; equipment_regulations — распознанное направление",
                    "case6": "JSON: path — связь модели X с документом; source — Neo4j",
                    "case7": "JSON: items — найденный текст; source — документ и страница",
                }[chapter["name"]]
            if caption.startswith("Конец JSON"):
                caption = {
                    "case1": "Конец JSON · trace_id помогает найти запрос в диагностике",
                    "case2": "generation.status=ok · проверены формат и ссылки; сверяйте текст с PDF",
                    "case3": "forbidden · обработчик источника не вызывался; это ожидаемый отказ",
                    "case6": "Equipment → HAS_REGULATION → Document · связь оборудования с документом",
                    "case7": "Поиск: status=ok · модель: generation.status=unavailable · выдержки сохранены",
                }[chapter["name"]]
            if caption.startswith("Ответ модели:"):
                caption = "Модель использовала лучшую выдержку · сравните ответ и исходный PDF ниже"
            if chapter["name"] == "case7" and caption.startswith("Запрос отправляется"):
                caption = "Контролируемая приостановка Ollama · отправляем PDF-запрос"
            if chapter["name"] == "case7" and caption.startswith("Модель не сформулировала"):
                caption = f"Ожидание сокращено монтажом: фактически {failure_elapsed:.1f} с. Модель не сформулировала ответ; найденный текст доступен ниже."
            if rate > 1:
                caption = ("Появление текста замедлено ×12 · не реальное время. SSE доставляет части ответа, но не ускоряет вычисления модели." if rate == 12 else
                           "Воспроизведение замедлено ×3 · не реальное время")
            raw_start = left - source_capture["origin"] + source_capture["raw_offset"]
            length = right - left
            frames = math.ceil(length * rate * 30)
            duration = frames / 30
            png, clip = editdir / f"{chapter['name']}-{j:03}.png", editdir / f"{chapter['name']}-{j:03}.mp4"
            caption_image(png, caption)
            args = ["ffmpeg", "-v", "error", "-y", "-ss", str(max(0, raw_start)), "-i", source_capture["raw"],
                    "-loop", "1", "-i", str(png), "-filter_complex",
                    f"[0:v]trim=duration={length},setpts={rate}*(PTS-STARTPTS),fps=30,scale=1920:1344,pad=1920:1440:0:0:color=0x0b2448[v];[v][1:v]overlay=0:1344:shortest=1[out]",
                    "-map", "[out]", "-frames:v", str(frames), "-an", "-c:v", "libx264", "-preset", "veryfast",
                    "-crf", "19", "-threads", "2", "-pix_fmt", "yuv420p", str(clip)]
            jobs.append((args, clip))
            order.append(clip)
            segments.append({"case": chapter["name"], "start": cursor, "duration": duration,
                             "raw_start": raw_start, "raw_duration": length, "rate": rate, "caption": caption,
                             "raw": source_capture["raw"], "clip": str(clip)})
            cursor += duration
        timeline.append({"name": chapter["name"], "title": chapter["title"], "start": start,
                         "duration": cursor-start, "speech": SPEECH[chapter["name"]]})
    add_card("end", ["Данные · Черновик · Готовый ответ", "При отказе модели найденные выдержки остаются",
                     "Ollama восстановлена; контрольный запрос успешен"], 10)
    timeline.append({"name": "end", "title": "Завершение", "start": cursor, "duration": 10})
    save(out / "timeline-planned.json", timeline)
    save(out / "segments.json", segments)

    def encode(job):
        args, clip = job
        if not clip.exists():
            run(args)
        return clip

    with ThreadPoolExecutor(max_workers=3) as pool:
        for i, _ in enumerate(pool.map(encode, jobs)):
            if i % 15 == 0:
                print(f"ENCODE {i+1}/{len(jobs)}", flush=True)
    # Use actual encoded durations, rather than predicted frame rounding, for final timecodes.
    actual = {str(p): float(probe(p)["format"]["duration"]) for p in order}
    offset = actual[str(editdir / "intro.mp4")]
    timeline[0]["duration"] = offset
    for chapter in timeline[1:-1]:
        name = chapter["name"]
        duration = sum(actual[str(p)] for p in order if p.name.startswith(name + "-"))
        chapter["start"], chapter["duration"] = offset, duration
        offset += duration
    timeline[-1]["start"] = offset
    metadata = editdir / "chapters.ffmetadata"
    fields = [";FFMETADATA1", "title=RouteGuard — обучающая демонстрация"]
    for chapter in timeline:
        fields.extend(["[CHAPTER]", "TIMEBASE=1/1000",
                       f"START={round(chapter['start'] * 1000)}",
                       f"END={round((chapter['start'] + chapter['duration']) * 1000)}",
                       "title=" + chapter["title"]])
    metadata.write_text("\n".join(fields) + "\n")
    listing = editdir / "concat.txt"
    listing.write_text("".join(f"file '{p.name}'\n" for p in order))
    final = out / "routeguard-educational-demo.mp4"
    run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(listing),
         "-i", str(metadata), "-map", "0:v", "-map_metadata", "1", "-map_chapters", "1",
         "-c", "copy", "-movflags", "+faststart", str(final)])
    run(["ffmpeg", "-v", "error", "-xerror", "-i", str(final), "-f", "null", "-"])
    meta = probe(final)
    assert not any(s["codec_type"] == "audio" for s in meta["streams"])
    assert sum(s["codec_type"] == "video" for s in meta["streams"]) == 1
    assert meta["streams"][0]["width"] == 1920 and meta["streams"][0]["height"] == 1440
    save(out / "video-metadata.json", meta)
    save(out / "timeline.json", timeline)
    text = ["# Текст к обучающему видео RouteGuard\n\nФактические таймкоды готового MP4. Видео без звука; пояснения также показаны в нижней полосе вне интерфейса. Появление текста замедлено ×12, быстрые запросы ×3. Середина ожидания Ollama вырезана с явной подписью.\n"]
    for chapter in timeline:
        text.append(f"## {stamp(chapter['start'])}–{stamp(chapter['start']+chapter['duration'])} — {chapter['title']}\n\n{chapter.get('speech', 'Все данные учебные.')}\n")
    (out / "speech-video.md").write_text("\n".join(text))
    print(f"VIDEO PASS: {meta['format']['duration']} seconds", flush=True)


async def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--mode", choices=("preflight", "record", "combine", "edit"), required=True)
    parser.add_argument("--only-case7", action="store_true", help="Record a separate, real failure chapter")
    parser.add_argument("--first-take", type=Path)
    parser.add_argument("--last-take", type=Path)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    if args.mode == "combine":
        if not args.first_take or not args.last_take:
            parser.error("combine requires --first-take and --last-take")
        combine_takes(args.output, args.first_take, args.last_take)
        return
    if args.mode == "edit":
        edit(args.output)
        return
    if args.mode == "record" and (args.output / "capture.json").exists():
        raise ValueError("use_new_capture_directory")
    # Own only this API process; never stop a pre-existing listener.
    async with httpx.AsyncClient(trust_env=False) as c:
        try:
            await c.get(BASE + "/health/live", timeout=1)
        except httpx.ConnectError:
            pass
        else:
            raise ValueError("api_port_in_use")
    env = {**os.environ, "ENABLE_ROUTER": "1", "ALL_SOURCES": "1", "ENABLE_TELEMETRY": "1",
           "ENABLE_GENERATION": "1", "DEMO_MODE": "0", "DEMO_FAIL_COUNT": "0",
           "ROUTING_THRESHOLD": ".87", "ROUTING_MARGIN": ".035", "HF_HUB_OFFLINE": "1"}
    with (args.output / "server.log").open("w") as log:
        proc = subprocess.Popen([sys.executable, "-m", "uvicorn", "knowledge_platform.main:app",
            "--host", "127.0.0.1", "--port", "8000", "--no-access-log"], env=env, stdout=log, stderr=log)
        try:
            async with httpx.AsyncClient(trust_env=False) as c:
                for _ in range(90):
                    try:
                        if (await c.get(BASE + "/health/live", timeout=1)).is_success:
                            break
                    except httpx.ConnectError:
                        pass
                    assert proc.poll() is None
                    await asyncio.sleep(.5)
                else:
                    raise TimeoutError("api_not_ready")
            await preflight(args.output)
            if args.mode == "record":
                await Capture(args.output, only_case7=args.only_case7).record()
            else:
                async with async_playwright() as pw:
                    browser = await pw.chromium.launch(channel="chrome", headless=True)
                    page = await browser.new_page(viewport={"width": WIDTH, "height": HEIGHT})
                    await page.goto(BASE, wait_until="networkidle")
                    await page.screenshot(path=str(args.output / "layout.png"))
                    await page.locator("#username").click()
                    await page.locator("#username").select_option("engineer")
                    await page.keyboard.press("Escape")
                    assert await page.locator("#username").input_value() == "engineer"
                    print("ROLE SELECTION PASS: native select option", flush=True)
                    await browser.close()
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=15)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except Exception as exc:  # noqa: BLE001 - never print credentials from browser exceptions
        print("FAILED: " + type(exc).__name__ + " (details withheld)", flush=True)
        for frame in traceback.extract_tb(exc.__traceback__):
            print(f"  {Path(frame.filename).name}:{frame.lineno} {frame.name}", flush=True)
        # Sanitized diagnostics: no locals, login bodies or exception traces are persisted.
        message = str(exc)
        for key, value in os.environ.items():
            if any(part in key for part in ("PASSWORD", "TOKEN", "KEY", "DATABASE_URL")) and value:
                message = message.replace(value, "[REDACTED]")
        print(message[:1200], flush=True)
        raise SystemExit(1) from None
