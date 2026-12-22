"""Short real-browser demo. Silent, explicit cuts, no API or model response mocks."""

import argparse
import asyncio
import json
import os
import signal
import subprocess
import sys
import time
from pathlib import Path
from urllib.parse import urlparse

import httpx
from playwright.async_api import async_playwright, expect

expect.set_options(timeout=45000)

BASE = "http://127.0.0.1:8000"
CHAPTERS = [
    (
        "intro",
        "RouteGuard: что это",
        8,
        "RouteGuard помогает найти статус заявки, инструкцию или регламент. Пользователь задаёт вопрос в одном окне. Все данные в этом примере учебные.",
    ),
    (
        "sql",
        "Заявки и доступ",
        16,
        "Сначала узнаём статус заявки. Сервер возвращает её карточку. Для недоступной ему заявки оператор видит пустой результат. Права проверяет приложение.",
    ),
    (
        "stream",
        "SSE: текст появляется постепенно • замедлено ×12",
        6,
        "Сначала видны найденные фрагменты PDF. Затем текст ответа приходит частями — это непроверенный черновик. Запись замедлена в 12 раз, чтобы увидеть изменения. В конце пометка исчезает: ответ готов. До завершения генерации уже можно читать начало.",
    ),
    (
        "graph",
        "Регламенты оборудования",
        11,
        "Инженер запрашивает регламенты модели. Приложение находит связанные документы в графовой базе. Здесь генерация текста не нужна.",
    ),
    (
        "clarify",
        "Уточнение и проверка прав",
        20,
        "Если вопрос неоднозначен, приложение предлагает выбрать направление. Выбор статуса возвращает заявку. Но выбор недоступного направления не даёт новых прав: оператор получает отказ.",
    ),
    (
        "cancel",
        "Отмена предыдущего запроса",
        11,
        "Выход из аккаунта отменяет текущий запрос. Интерфейс очищает ответ и не показывает поздние фрагменты. Так старый текст не попадает в новый запрос.",
    ),
    (
        "fallback",
        "Если модель не отвечает",
        15,
        "Здесь мы специально остановили модель. Ожидание вырезано. Модель не подготовила ответ, но поиск сработал: текст инструкции и номер страницы остаются на экране. JSON открывать не нужно.",
    ),
    (
        "retry",
        "Ограниченный повтор",
        13,
        "Для этого примера включена имитация временного сбоя. В диагностике видны две попытки чтения заявки. Повтор ограничен, бесконечного ожидания нет.",
    ),
    (
        "end",
        "Что получилось",
        9,
        "В проекте работают три направления поиска, проверка доступа и потоковый ответ. Следующий шаг: проверить точность ответов по документам и измерить задержку на большем наборе запросов.",
    ),
]


def command(args):
    subprocess.run(
        args, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
    )


def probe(path):
    return json.loads(
        subprocess.check_output(
            [
                "ffprobe",
                "-v",
                "error",
                "-show_format",
                "-show_streams",
                "-of",
                "json",
                str(path),
            ]
        )
    )


def draft_segments(raw, pixel):
    """Find the draft badge in recorded frames, independent of browser clock drift."""
    x, y = pixel
    rgb = subprocess.check_output(
        [
            "ffmpeg",
            "-v",
            "error",
            "-i",
            str(raw),
            "-vf",
            f"fps=25,crop=2:2:{x}:{y},scale=1:1:flags=neighbor",
            "-f",
            "rawvideo",
            "-pix_fmt",
            "rgb24",
            "-",
        ]
    )
    hits = [
        i // 3 / 25
        for i in range(0, len(rgb), 3)
        if all(
            abs(a - b) < 15
            for a, b in zip(rgb[i : i + 3], (255, 241, 196), strict=True)
        )
    ]
    if len(hits) < 3:
        raise ValueError("draft_not_visible_in_recorded_frames")
    first, last = hits[0], hits[-1]
    # Show sources, the complete growth of the draft, then the final state.
    raw_end = float(probe(raw)["format"]["duration"])
    return [(max(0, first - 0.4), last + 0.08), (last + 0.8, min(raw_end, last + 4.8))]


async def login(page, role, base=BASE):
    await page.goto(base, wait_until="networkidle")
    await page.locator("#username").select_option(role)
    await page.locator("#password").fill(os.environ[role.upper() + "_PASSWORD"])
    await page.locator("#login button:not([type])").click()
    await expect(page.locator("#identity")).to_have_text("Выполнен вход: " + role)
    await expect(page.locator("#password")).to_have_value("")


async def result(page, response, expected):
    assert "text/event-stream" in response.headers.get("content-type", "")
    # Chrome does not expose a cancelled SSE reader body through getResponseBody.
    # Read the real UI's final object only after its trace marker is populated.
    await expect(page.locator("#trace")).not_to_be_empty()
    data = json.loads(await page.locator("#result").text_content())
    assert data["status"] == expected
    assert data["trace_id"]
    await expect(page.locator("#result")).not_to_be_visible()
    assert not await page.locator("#technical-details").evaluate("e => e.open")
    if data.get("items"):
        await expect(page.locator("#sources-panel")).to_be_visible()
        await expect(page.locator("#sources")).not_to_be_empty()
    await page.locator("#query-form").evaluate(
        "e=>window.scrollTo(0,e.getBoundingClientRect().top+window.scrollY-75)"
    )

    return data


async def query(page, text, expected="ok"):
    await page.locator("#query").fill(text)
    async with page.expect_response(lambda r: r.url.endswith("/api/query")) as pending:
        await page.locator("#query-form button").click()
    return await result(page, await pending.value, expected)


async def choose(page, route, expected):
    async with page.expect_response(lambda r: r.url.endswith("/api/query")) as pending:
        await (
            page.locator("#choices")
            .get_by_role("button", name=route, exact=True)
            .click()
        )
    return await result(page, await pending.value, expected)


class Recorder:
    def __init__(self, out, pid):
        self.out, self.pid = out, pid
        self.evidence = []
        self.timeline = []
        if (out / "timeline.json").exists():
            self.timeline = json.loads((out / "timeline.json").read_text())
            self.evidence = json.loads((out / "checks.json").read_text())

    async def hold(self, page, seconds=2):
        await page.wait_for_timeout(seconds * 1000)

    async def banner(self, page, title):
        await page.evaluate(
            """title=>{let b=document.getElementById('recording-caption');if(!b){b=document.createElement('div');b.id='recording-caption';b.style='position:fixed;top:0;left:0;right:0;z-index:99999;background:#4a25b8;color:white;font:600 23px Arial;padding:12px 30px';document.body.appendChild(b)}b.textContent=title}""",
            title,
        )

    async def focus(self, page):
        await page.locator("#query-form").evaluate(
            "e=>window.scrollTo(0,e.getBoundingClientRect().top+window.scrollY-75)"
        )

    async def scene(self, page, name, title):
        if name in {"intro", "end"}:
            body = (
                "<h1>RouteGuard</h1><h2>Поиск информации об оборудовании</h2><p>Заявки · PDF-инструкции · Регламенты</p><p>Доступ проверяет сервер<br>Ответ по PDF приходит постепенно</p><small>Новая запись настоящего стенда. Без звука.<br>Паузы сокращены монтажом. Все данные учебные.</small>"
                if name == "intro"
                else "<h1>От вопроса до ответа с источником</h1><p>Три направления поиска<br>Права доступа на сервере<br>Потоковый ответ и отмена запроса</p><h2>Следующий шаг</h2><p>Оценить точность ответов и задержку<br>на более широком наборе вопросов</p>"
            )
            path = self.out / f"{name}.html"
            path.write_text(
                '<!doctype html><meta charset="utf-8"><style>body{margin:0;background:#302070;color:white;font:32px Arial;padding:80px}h1{font-size:58px}h2{font-size:35px}p{line-height:1.6}small{font-size:22px;color:#ddd}</style>'
                + body
            )
            await page.goto(path.resolve().as_uri())
            await self.hold(page, 0.5)
            self.start = time.monotonic()
            return
        await login(
            page,
            "engineer" if name == "graph" else "operator",
            "http://127.0.0.1:8001" if name == "retry" else BASE,
        )
        await self.banner(page, title)
        await self.focus(page)
        await self.hold(page, 0.5)
        self.start = time.monotonic()
        if name == "sql":
            await page.locator("#query").fill("Какой статус заявки ТО-104?")
            await self.hold(page, 1.5)
            d = await query(page, "Какой статус заявки ТО-104?")
            assert d["items"][0]["source"]["system"] == "postgresql"
            await self.hold(page, 4)
            await page.locator("#query").fill("Какой статус заявки ТО-105?")
            await self.hold(page, 1)
            await query(page, "Какой статус заявки ТО-105?", "not_found")
            await self.hold(page, 3)
        elif name == "stream":
            await page.evaluate(
                """()=>{window.draftEvents=[];window.draftSeen=false;new MutationObserver(()=>{const label=document.getElementById('draft-status').textContent;const text=document.getElementById('answer').textContent;if(label&&text){window.draftSeen=true;window.draftEvents.push({t:performance.now(),length:text.length})}}).observe(document.getElementById('answer'),{childList:true,subtree:true,characterData:true})}"""
            )
            await page.locator("#query").fill("Как очистить фильтр?")
            await self.hold(page, 0.3)
            self.start = time.monotonic()
            async with page.expect_response(
                lambda r: r.url.endswith("/api/query")
            ) as pending:
                await page.locator("#query-form button").click()
            response = await pending.value
            await self.focus(page)
            await page.wait_for_function(
                "() => document.getElementById('draft-status').textContent && document.getElementById('answer').textContent.length > 10"
            )
            box = await page.locator("#draft-status").bounding_box()
            self.draft_pixel = (int(box["x"] + 8) // 2 * 2, int(box["y"] + 8) // 2 * 2)
            await page.screenshot(path=str(self.out / "draft.png"))
            d = await result(page, response, "ok")
            await self.banner(page, "Ответ готов • обычная скорость")
            self.stream_done = time.monotonic()
            assert d["generation"]["status"] == "ok"
            assert d["items"][0]["source"]["format"] == "pdf"
            assert await page.evaluate("window.draftSeen")
            events = await page.evaluate("window.draftEvents")
            (self.out / "stream-events.json").write_text(json.dumps(events, indent=2))
            self.evidence.append(
                {
                    "stream_draft_observed": True,
                    "draft_updates": len(events),
                    "generation": "ok",
                    "slowdown_factor": 12,
                    "trace_id": d["trace_id"],
                }
            )
            await expect(page.locator("#draft-status")).to_have_text("")
            await expect(page.locator("#citations")).not_to_be_empty()
            await self.hold(page, 4)
        elif name == "graph":
            await page.locator("#query").fill("Какие регламенты относятся к модели X?")
            await self.hold(page, 1.5)
            d = await query(page, "Какие регламенты относятся к модели X?")
            assert len(d["items"]) == 4
            assert d["items"][0]["path"][1]["type"] == "HAS_REGULATION"
            await self.hold(page, 3)
        elif name == "clarify":
            await page.locator("#query").fill(
                "Нужны статус заявки ТО-104 и инструкция по очистке фильтра"
            )
            await self.hold(page, 1)
            await query(
                page,
                "Нужны статус заявки ТО-104 и инструкция по очистке фильтра",
                "clarify",
            )
            await self.hold(page, 2)
            await choose(page, "ticket_status", "ok")
            await self.hold(page, 3)
            await query(
                page,
                "Хочу проверить ремонт и посмотреть регламент оборудования",
                "clarify",
            )
            await self.hold(page, 2)
            await choose(page, "equipment_regulations", "forbidden")
            await self.hold(page, 3)
        elif name == "cancel":
            await page.locator("#query").fill("Как очистить фильтр?")
            await self.hold(page, 1.5)
            async with page.expect_response(lambda r: r.url.endswith("/api/query")):
                await page.locator("#query-form button").click()
            await page.wait_for_function(
                "() => document.getElementById('status').textContent.includes('Генерируется')"
            )
            assert not await page.locator("#trace").text_content()
            await page.locator("#logout").click()
            await expect(page.locator("#identity")).to_have_text("Вход не выполнен")
            await self.hold(page, 2)
            await expect(page.locator("#answer")).to_have_text("")
            await expect(page.locator("#result")).to_have_text("")
            self.evidence.append(
                {"cancel_during_generation": True, "late_answer_absent": True}
            )
            await self.focus(page)
            await self.hold(page, 2)
        elif name == "fallback":
            comm = subprocess.check_output(
                ["ps", "-p", str(self.pid), "-o", "comm="], text=True
            ).strip()
            if Path(comm).name != "ollama":
                raise ValueError("pid_is_not_ollama")
            await self.banner(
                page, "Проверка отказа: модель остановлена • ожидание 30 с вырезано"
            )
            await page.locator("#query").fill("Как очистить фильтр?")
            await self.hold(page, 1.5)
            os.kill(self.pid, signal.SIGSTOP)
            try:
                began = time.monotonic()
                task = asyncio.create_task(query(page, "Как очистить фильтр?"))
                await self.hold(page, 3)
                self.cut_start = time.monotonic()
                d = await task
                self.cut_end = time.monotonic() - 0.3
                assert d["generation"]["status"] == "unavailable"
                assert d["items"]
                await expect(page.locator("#sources")).to_contain_text(
                    d["items"][0]["text"]
                )
                await expect(page.locator("#answer")).to_contain_text(
                    "Проверенный ответ модели недоступен"
                )
                await self.banner(
                    page, "Модель не ответила • найденная инструкция доступна ниже"
                )
                assert time.monotonic() - began >= 29
                self.evidence.append(
                    {
                        "real_ollama_pause": True,
                        "timeout_seconds": round(time.monotonic() - began, 2),
                        "excerpts_preserved": True,
                    }
                )
            finally:
                os.kill(self.pid, signal.SIGCONT)
            await self.hold(page, 4)
        elif name == "retry":
            await self.banner(
                page, "ДЕМО: первый сбой имитируется, повтор читает настоящую заявку"
            )
            d = await query(page, "Какой статус заявки ТО-104?")
            assert d["demo_mode"]
            await self.hold(page, 2)
            async with httpx.AsyncClient(trust_env=False) as c:
                for _ in range(25):
                    r = await c.get(
                        "http://127.0.0.1:16686/api/traces/" + d["trace_id"]
                    )
                    if r.is_success and r.json().get("data"):
                        break
                    await asyncio.sleep(0.5)
                spans = r.json()["data"][0]["spans"]
                assert sum(s["operationName"] == "execute_handler" for s in spans) == 2
            await page.goto("http://127.0.0.1:16686/trace/" + d["trace_id"])
            await expect(page.get_by_text("bounded_retry", exact=True)).to_be_visible()
            await self.banner(
                page, "ДЕМО: две попытки чтения и один ограниченный повтор"
            )
            await self.hold(page, 3)
            self.evidence.append({"retry_trace_id": d["trace_id"], "attempts": 2})

    async def run(self):
        async with async_playwright() as pw:
            browser = await pw.chromium.launch(
                channel="chrome",
                headless=True,
                env={
                    k: os.environ[k]
                    for k in ("PATH", "HOME", "TMPDIR")
                    if k in os.environ
                },
            )
            try:
                for name, title, min_duration, speech in CHAPTERS:
                    if any(c["name"] == name for c in self.timeline):
                        print("REUSE " + name, flush=True)
                        continue
                    self.cut_start = self.cut_end = self.stream_done = None
                    context = await browser.new_context(
                        viewport={"width": 1280, "height": 900},
                        locale="ru-RU",
                        record_video_dir=str(self.out / "raw"),
                        record_video_size={"width": 1280, "height": 900},
                    )

                    async def local_only(route):
                        host = urlparse(route.request.url).hostname
                        if host and host not in {"localhost", "127.0.0.1"}:
                            await route.abort()
                        else:
                            await route.continue_()

                    await context.route("**/*", local_only)
                    origin = time.monotonic()
                    page = await context.new_page()
                    page.set_default_timeout(45000)
                    # Keep browser frames flowing during static holds for reliable video timing.
                    await page.add_init_script("""document.addEventListener('DOMContentLoaded',()=>{
                      const style=document.createElement('style');
                      style.textContent='@keyframes recordingPulse{from{transform:translateX(0)}to{transform:translateX(12px)}}';
                      document.head.append(style);
                      const dot=document.createElement('div');
                      dot.style='position:fixed;bottom:8px;right:24px;width:5px;height:5px;border-radius:50%;background:#cbd2df;z-index:9999;animation:recordingPulse .3s infinite alternate linear';
                      document.body.append(dot);
                    })""")
                    try:
                        await self.scene(page, name, title)
                        elapsed = time.monotonic() - self.start
                        if self.cut_start:
                            elapsed -= self.cut_end - self.cut_start
                        await self.hold(page, max(1, min_duration - elapsed))
                        await page.screenshot(path=str(self.out / f"{name}.png"))
                        end = time.monotonic()
                    finally:
                        await context.close()
                    raw = Path(await page.video.path())
                    rawtime = float(probe(raw)["format"]["duration"])
                    offset = rawtime - (end - origin)
                    start = max(0, self.start - origin + offset)
                    stop = rawtime
                    segments = (
                        [(start, stop)]
                        if self.cut_start is None
                        else [
                            (start, self.cut_start - origin + offset),
                            (self.cut_end - origin + offset, stop),
                        ]
                    )
                    rates = [1] * len(segments)
                    if name == "stream":
                        segments = draft_segments(raw, self.draft_pixel)
                        rates = [12, 1]
                    edits = []
                    for j, (a, b) in enumerate(segments):
                        clip = self.out / f"{name}-{j}.mp4"
                        command(
                            [
                                "ffmpeg",
                                "-v",
                                "error",
                                "-y",
                                "-ss",
                                str(a),
                                "-i",
                                str(raw),
                                "-vf",
                                f"trim=duration={b - a},setpts={rates[j]}*(PTS-STARTPTS),fps=25,scale=1280:900",
                                "-an",
                                "-c:v",
                                "libx264",
                                "-preset",
                                "fast",
                                "-crf",
                                "20",
                                "-pix_fmt",
                                "yuv420p",
                                str(clip),
                            ]
                        )
                        edits.append(clip)
                    listing = self.out / f"{name}-concat.txt"
                    listing.write_text("".join(f"file '{p.name}'\n" for p in edits))
                    clip = self.out / f"{name}.mp4"
                    command(
                        [
                            "ffmpeg",
                            "-v",
                            "error",
                            "-y",
                            "-f",
                            "concat",
                            "-safe",
                            "0",
                            "-i",
                            str(listing),
                            "-c",
                            "copy",
                            str(clip),
                        ]
                    )
                    if name in {"intro", "end"}:
                        # Chrome may record no frames while a local title card is static.
                        command(
                            [
                                "ffmpeg",
                                "-v",
                                "error",
                                "-y",
                                "-loop",
                                "1",
                                "-i",
                                str(self.out / f"{name}.png"),
                                "-t",
                                str(min_duration),
                                "-vf",
                                "fps=25",
                                "-an",
                                "-c:v",
                                "libx264",
                                "-preset",
                                "fast",
                                "-crf",
                                "20",
                                "-pix_fmt",
                                "yuv420p",
                                str(clip),
                            ]
                        )
                    duration = float(probe(clip)["format"]["duration"])
                    self.timeline.append(
                        {
                            "name": name,
                            "title": title,
                            "duration": duration,
                            "speech": speech,
                            "raw": raw.name,
                            "kept_segments": segments,
                            "playback_time_multipliers": rates,
                        }
                    )
                    self.evidence.append({"scene": name, "status": "PASS"})
                    (self.out / "checks.json").write_text(
                        json.dumps(self.evidence, ensure_ascii=False, indent=2)
                    )
                    (self.out / "timeline.json").write_text(
                        json.dumps(self.timeline, ensure_ascii=False, indent=2)
                    )
                    print("PASS " + name, flush=True)
            finally:
                await browser.close()
        listing = self.out / "concat.txt"
        listing.write_text("".join(f"file '{c['name']}.mp4'\n" for c in self.timeline))
        final = self.out / "routeguard-demo-short.mp4"
        command(
            [
                "ffmpeg",
                "-v",
                "error",
                "-y",
                "-f",
                "concat",
                "-safe",
                "0",
                "-i",
                str(listing),
                "-c",
                "copy",
                "-movflags",
                "+faststart",
                str(final),
            ]
        )
        command(
            ["ffmpeg", "-v", "error", "-xerror", "-i", str(final), "-f", "null", "-"]
        )
        meta = probe(final)
        assert {s["codec_type"] for s in meta["streams"]} == {"video"}
        assert float(meta["format"]["duration"]) < 200
        (self.out / "video-metadata.json").write_text(json.dumps(meta, indent=2))
        elapsed = 0
        sections = [
            "# Короткий текст к видео RouteGuard\n\nВидео без звука. Читать своими словами. Паузы сокращены монтажом, ожидание таймаута вырезано с пометкой. Появление черновика показано в замедлении ×12 с подписью; финальный ответ — в обычной скорости.\n"
        ]

        def stamp(t):
            return f"{int(round(t)) // 60:02}:{int(round(t)) % 60:02}"

        for c in self.timeline:
            sections.append(
                f"## {stamp(elapsed)}–{stamp(elapsed + c['duration'])} — {c['title']}\n\n{c['speech']}\n"
            )
            elapsed += c["duration"]
        (self.out / "speech-video.md").write_text("\n".join(sections))
        print("VIDEO seconds=" + str(round(elapsed, 2)), flush=True)


async def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--ollama-pid", type=int, required=True)
    parser.add_argument(
        "--resume",
        action="store_true",
        help="Reuse completed chapters from this output directory",
    )
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=args.resume)
    procs = []
    logs = []
    try:
        async with httpx.AsyncClient(trust_env=False) as c:
            for port in [8000, 8001]:
                try:
                    await c.get(f"http://127.0.0.1:{port}/health/live", timeout=1)
                except httpx.ConnectError:
                    pass
                else:
                    raise ValueError("recording_port_in_use")
        for port in [8000, 8001]:
            env = {
                **os.environ,
                "ENABLE_ROUTER": "1",
                "ALL_SOURCES": "1",
                "ENABLE_TELEMETRY": "1",
                "ROUTING_THRESHOLD": "0.87",
                "ROUTING_MARGIN": "0.035",
                "ENABLE_GENERATION": "1" if port == 8000 else "0",
                "DEMO_MODE": "1" if port == 8001 else "0",
                "DEMO_FAIL_COUNT": "1" if port == 8001 else "0",
                "DEMO_FAIL_ROUTE": "ticket_status",
            }
            log = (args.output / f"server-{port}.log").open("w")
            logs.append(log)
            procs.append(
                subprocess.Popen(
                    [
                        sys.executable,
                        "-m",
                        "uvicorn",
                        "knowledge_platform.main:app",
                        "--host",
                        "127.0.0.1",
                        "--port",
                        str(port),
                        "--no-access-log",
                    ],
                    env=env,
                    stdout=log,
                    stderr=log,
                )
            )
        async with httpx.AsyncClient(trust_env=False) as c:
            for port in [8000, 8001]:
                for _ in range(90):
                    try:
                        if (
                            await c.get(
                                f"http://127.0.0.1:{port}/health/live", timeout=1
                            )
                        ).is_success:
                            break
                    except httpx.ConnectError:
                        pass
                    if any(p.poll() is not None for p in procs):
                        raise RuntimeError("server_start_failed")
                    await asyncio.sleep(0.5)
                else:
                    raise TimeoutError("server_not_ready")
        await Recorder(args.output, args.ollama_pid).run()
        # Verify recovery without altering the recorded evidence.
        async with httpx.AsyncClient(trust_env=False, timeout=45) as c:
            token = (
                await c.post(
                    BASE + "/api/login",
                    json={
                        "username": "operator",
                        "password": os.environ["OPERATOR_PASSWORD"],
                    },
                )
            ).json()["access_token"]
            result = (
                await c.post(
                    BASE + "/api/query",
                    headers={"Authorization": "Bearer " + token},
                    json={"query": "Как очистить фильтр?"},
                )
            ).json()
            assert result.get("generation", {}).get("status") == "ok"
            await c.post(
                BASE + "/api/logout", headers={"Authorization": "Bearer " + token}
            )
        (args.output / "recovery.json").write_text('{"ollama_recovery":"PASS"}\n')
    finally:
        for p in procs:
            p.terminate()
            try:
                p.wait(timeout=15)
            except subprocess.TimeoutExpired:
                p.kill()
                p.wait()
        for log in logs:
            log.close()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except Exception as exc:  # noqa: BLE001 - prevent credential-bearing browser errors
        print(
            "FAILED: " + type(exc).__name__ + " (credential-bearing details omitted)",
            file=sys.stderr,
        )
        sys.exit(1)
