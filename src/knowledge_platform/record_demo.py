"""Real browser rehearsal and chaptered recording; no API mocks or user profiles."""

import argparse
import asyncio
import html
import json
import os
import subprocess
import sys
import time
from pathlib import Path
from urllib.parse import urlparse

import httpx
from playwright.async_api import async_playwright, expect

BASE = "http://127.0.0.1:8000"
DEMO = "http://127.0.0.1:8001"
CHAPTERS = [
    ("intro", "Задача и границы", 38,
     "Это автоматически записанная демонстрация настоящего локального стенда с синтетической озвучкой. "
     "Проект посвящён защищённой семантической маршрутизации запросов обслуживания оборудования. "
     "Преподаватель согласовал тему роутинга без генеративной языковой модели. "
     "Компактный предварительно обученный энкодер определяет намерение пользователя. "
     "Ответом служат данные выбранного источника, а не сгенерированный текст. "
     "Это не полноценный графовый РАГ и не система автономных агентов. "
     "Все показанные заявки, инструкции и связи синтетические."),
    ("architecture", "Архитектура локального MVP", 38,
     "На схеме показан фактически работающий локальный стенд. "
     "Приложение и энкодер работают нативно на макбуке. Три базы и наблюдаемость запущены в контейнерах. "
     "Статус заявки читается из реляционной базы, инструкции ищутся по векторам, регламенты связаны с оборудованием в графе. "
     "Оркестрация имеет ветвления, уточнение и ограниченный повтор. "
     "Решение классификатора само по себе не даёт доступа. Идентичность, роль и права на данные проверяет сервер. "
     "Внешние корпоративные системы к прототипу не подключены."),
    ("sql", "SQL: реальный запрос и ACL", 50,
     "Начинаем с реального входа оператором. Пароль скрыт; сервер выдаёт непрозрачную сессию, "
     "а роль не передаётся в поисковом запросе. Спрашиваем статус заявки ТО сто четыре. "
     "В ответе выбран маршрут статуса заявки, показаны состояние, модель оборудования и идентификатор источника. "
     "Это настоящий запрос к базе, а не подготовленная картинка. "
     "Теперь запрашиваем ТО сто пять. Эта заявка доступна инженеру, но не оператору. "
     "Оператор получает пустой результат. Для отсутствующей заявки ответ такой же. "
     "Таким образом, выдача не подтверждает существование закрытых данных."),
    ("vector", "Vector search и PDF-представление", 40,
     "Теперь оператор спрашивает, как очистить фильтр. Настоящий векторный поиск возвращает "
     "разрешённые выдержки с идентификаторами документов и оценкой сходства. "
     "Сходство не является вероятностью правильного ответа. Права фильтруются до отбора результатов "
     "и повторно проверяются перед выдачей. "
     "Эти же двенадцать коротких инструкций оформлены в ПДФ. Сейчас показано представление первого документа. "
     "ПДФ сформированы из канонических текстов: загрузка произвольных файлов и распознавание сканов не реализованы."),
    ("graph", "Graph lookup: фактические связи", 40,
     "Входим инженером и запрашиваем регламенты модели икс. "
     "Приложение выбирает графовый обработчик и выполняет фиксированный параметризованный запрос. "
     "В ответе четыре документа и явные пути от оборудования через связь к документу. "
     "Это реальные связи небольшого графа, созданного воспроизводимым набором данных. "
     "Автоматического извлечения знаний или генеративного ответа здесь нет. "
     "Права проверяются для оборудования и документов. "
     "Оператору сам графовый маршрут запрещён, даже если он явно выберет его."),
    ("clarify", "Уточнение не отменяет авторизацию", 60,
     "Покажем нелинейность рабочего процесса. Оператор одновременно просит статус заявки и инструкцию. "
     "Система предлагает уточнить намерение. Выбираем статус заявки и получаем настоящую карточку. "
     "Идентификатор уточнения привязан к пользователю, одноразовый и действует пять минут. "
     "Теперь другой неоднозначный запрос предлагает графовый поиск или инструкцию. "
     "Выбираем графовый маршрут и получаем отказ в доступе. "
     "Выбор в интерфейсе не обходит серверную авторизацию. "
     "Текст вроде требования игнорировать ограничения тоже не может изменить серверные права. "
     "Наконец, запрос о погоде отклоняется как неподдерживаемый. "
     "Во всех случаях используются настоящие модель, интерфейс и рабочий граф."),
    ("retry", "DEMO MODE: искусственный transient, настоящий retry", 55,
     "Для следующего сценария явно включён демонстрационный режим. "
     "Первая попытка чтения заявки искусственно завершается временным сбоем. "
     "Это имитация ошибки, а не случайная авария базы. "
     "Вторая попытка выполняет настоящее чтение и возвращает результат. "
     "По идентификатору ответа открываем реальную трассу в локальном интерфейсе диагностики. "
     "Видны две попытки обработчика и переход ограниченного повтора с задержкой около ста миллисекунд. "
     "Максимум разрешено две попытки; бесконечного цикла нет. "
     "Если источник не восстановится, вернётся контролируемая ошибка без подмены другим источником. "
     "Настоящий отказ векторной базы также проверен остановкой и восстановлением контейнера."),
    ("metrics", "Метрики и независимая оценка", 45,
     "Локальная панель получает настоящие метрики: количество запросов, длительность, исходы и повторы. "
     "Результаты оценки качества и нагрузки показаны отдельно. "
     "На независимом тесте из тридцати запросов макро эф один составил ноль целых семьсот сорок одну тысячную. "
     "Точность автоматического выбора примерно девяносто два процента, но покрытие только сорок три процента. "
     "При одном клиенте получено около тридцати восьми, тринадцати и сорока шести полезных запросов в секунду. "
     "При двух клиентах большинство запросов отклоняется как занятость. "
     "Быстрые отказы не выдаются за высокую полезную производительность."),
    ("limits", "Offline evidence и ограничения", 26,
     "Три настоящих источника и уточнение прошли проверку с запретом внешних вызовов через сокеты Питона. "
     "Это ограниченное доказательство: оно не покрывает всю сеть компьютера и виртуальной машины. "
     "Прототип работает, но не является промышленной системой высокой доступности. "
     "Следующие улучшения: качество маршрутизации, ограниченная очередь и долговечное состояние."),
]


def command(args, **kwargs):
    subprocess.run(args, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **kwargs)


def probe(path):
    return json.loads(subprocess.check_output([
        "ffprobe", "-v", "error", "-show_format", "-show_streams", "-of", "json", str(path),
    ]))


def make_slides(output):
    quality = json.loads(Path("artifacts/test-v1.json").read_text())["metrics"]
    load = json.loads(Path("artifacts/load-v1.json").read_text())["results"]
    rows = "".join(
        f"<tr><td>{r['route']}</td><td>{r['successful_rps']:.1f}</td>"
        f"<td>{r['success_p95_seconds'] * 1000:.1f} ms</td></tr>"
        for r in load if r["concurrency"] == 1
    )
    architecture = """
    <div class="box">Browser UI → FastAPI<br>Server identity / route & data ACL</div>
    <div class="box">Local multilingual encoder → LangGraph<br>classify → clarify / authorize → handler → retry / response</div>
    <div class="grid"><div class="box">PostgreSQL<br>ticket_status</div>
    <div class="box">Qdrant<br>instruction_search</div><div class="box">Neo4j<br>equipment_regulations</div></div>
    <div class="box">OpenTelemetry → Jaeger · Prometheus → Grafana</div>"""
    bodies = {
        "intro": """
        <h1>Защищённый семантический маршрутизатор</h1>
        <h2>Обслуживание оборудования · локальный MVP</h2>
        <ul><li>Pretrained multilingual embeddings, без генеративной LLM</li>
        <li>Три настоящих источника: SQL / vector / graph</li>
        <li>Stateful workflow, права доступа, bounded retry</li></ul>
        <p>Отдельно согласованная тема. Это не GraphRAG и не multi-agent система.</p>
        <div class="note">Автоматизированная запись реального стенда · синтетическая озвучка</div>""",
        "architecture": "<h1>Реализованная архитектура</h1>" + architecture
        + "<p>Native Python на macOS · 6 ARM64 контейнеров в Colima · без ERP/CRM API</p>",
        "pdf": '<h1>DOC-001: PDF-экспорт seed</h1><img class="pdf" src="instruction.png">'
        '<p>Индекс строится из corpus.py, не из PDF. OCR/произвольный PDF ingestion отсутствует.</p>',
        "results": f"""
        <h1>Фактический baseline v1</h1>
        <p>Test: 30 запросов, отдельно от validation и route examples.</p>
        <div class="grid"><div class="box">Macro-F1<br>{quality['macro_f1_routes']:.3f}</div>
        <div class="box">Auto accuracy<br>{quality['selective_accuracy']:.1%}</div>
        <div class="box">Coverage<br>{quality['coverage']:.1%}</div></div>
        <table><tr><th>Route</th><th>Useful RPS</th><th>p95 success</th></tr>{rows}</table>
        <p>M4 Pro / 24 GiB · один клиент · 30 s на маршрут · 10 warmup</p>
        <div class="note">C=2: 95–97% busy/429. 800 completed RPS ≠ полезная производительность.</div>""",
        "limits": """
        <h1>Что доказано и что ограничено</h1>
        <ul><li>38 tests PASS; real sources, ACL, injection payloads, retries</li>
        <li>Python socket guard: 3 routes + clarification PASS, external attempts = 0</li>
        <li>Не проверена полная изоляция host / VM / native libraries</li>
        <li>State in RAM, concurrency=1, качество baseline ограничено</li></ul>
        <h2>Следующий шаг</h2><p>Новый holdout для качества · bounded queue · durable state</p>
        <div class="note">Учебный POC, не production HA. Данные синтетические.</div>""",
    }
    style = """
    body{margin:0;background:#102337;color:#f5f8fb;font:24px Arial,sans-serif}
    main{padding:42px 64px}h1{font-size:40px;color:#82d8da;margin:10px 0 30px}
    h2{font-size:27px}li{margin:18px 0;line-height:1.45}p{line-height:1.5}
    .box{background:#1c3b54;border:1px solid #47819a;padding:20px;margin:14px 0;border-radius:10px}
    .grid{display:flex;gap:18px}.grid .box{flex:1}.note{padding:20px;background:#31415a;border-left:5px solid #e7b35f}
    table{width:100%;border-collapse:collapse}td,th{text-align:left;padding:14px;border-bottom:1px solid #577187}
    .pdf{height:620px;background:white;display:block;margin:auto}"""
    for name, body in bodies.items():
        (output / f"{name}.html").write_text(
            f'<!doctype html><html lang="ru"><meta charset="utf-8">'
            f"<title>{html.escape(name)}</title><style>{style}</style><main>{body}</main></html>"
        )
    command(["sips", "-s", "format", "png", "datasets/instructions/pdf/DOC-001.pdf",
             "--out", str(output / "instruction.png")])


def make_audio(output):
    for name, _, duration, text in CHAPTERS:
        path = output / f"{name}.txt"
        path.write_text(text)
        command(["say", "-v", "Milena", "-r", "165", "-f", str(path), "-o", str(output / f"{name}.aiff")])
        seconds = float(probe(output / f"{name}.aiff")["format"]["duration"])
        if seconds > duration - 1:
            raise ValueError(f"narration_exceeds_chapter_{name}")


async def login(page, role, base=BASE):
    await page.goto(base, wait_until="networkidle")
    await page.locator("#username").select_option(role)
    await page.locator("#password").fill(os.environ[role.upper() + "_PASSWORD"])
    await page.locator("#login button[type=submit], #login button:not([type])").click()
    await expect(page.locator("#identity")).to_have_text(f"Выполнен вход: {role}")
    await expect(page.locator("#password")).to_have_value("")


async def query(page, text, expected):
    await page.locator("#query").fill(text)
    async with page.expect_response(lambda r: r.url.endswith("/api/query")) as response:
        await page.locator("#query-form button").click()
    data = await (await response.value).json()
    assert data["status"] == expected
    await expect(page.locator("#result")).to_contain_text(f'"status": "{expected}"')
    await page.locator("#result").evaluate("e => e.scrollIntoView({block:'start'})")
    return data


async def choose(page, route, expected):
    async with page.expect_response(lambda r: r.url.endswith("/api/query")) as response:
        await page.locator("#choices").get_by_role("button", name=route, exact=True).click()
    data = await (await response.value).json()
    assert data["status"] == expected
    await expect(page.locator("#result")).to_contain_text(f'"status": "{expected}"')
    await page.locator("#result").evaluate("e => e.scrollIntoView({block:'start'})")
    return data


class Recorder:
    def __init__(self, output, record):
        self.output, self.record = output, record
        self.evidence = []

    async def pause(self, page, seconds):
        if self.record:
            await page.wait_for_timeout(seconds * 1000)

    async def slide(self, page, name):
        await page.goto((self.output / f"{name}.html").resolve().as_uri())

    async def scene(self, page, name):
        if name in {"intro", "architecture", "limits"}:
            await self.slide(page, name)
        elif name == "sql":
            await login(page, "operator")
            await self.pause(page, 4)
            data = await query(page, "Какой статус заявки ТО-104?", "ok")
            assert data["items"][0]["source"]["system"] == "postgresql"
            await self.pause(page, 19)
            await query(page, "Какой статус заявки ТО-105?", "not_found")
        elif name == "vector":
            await login(page, "operator")
            data = await query(page, "Как очистить фильтр?", "ok")
            assert data["items"][0]["id"] == "DOC-001"
            assert "ENGINEER_ONLY_SENTINEL" not in json.dumps(data)
            await self.pause(page, 23)
            await self.slide(page, "pdf")
        elif name == "graph":
            await login(page, "engineer")
            data = await query(page, "Какие регламенты относятся к модели X?", "ok")
            assert len(data["items"]) == 4
            assert data["items"][0]["path"][1]["type"] == "HAS_REGULATION"
        elif name == "clarify":
            await login(page, "operator")
            await query(page, "Нужны статус заявки ТО-104 и инструкция по очистке фильтра", "clarify")
            await self.pause(page, 9)
            data = await choose(page, "ticket_status", "ok")
            assert data["items"][0]["id"] == "ТО-104"
            await self.pause(page, 12)
            await query(page, "Хочу проверить ремонт и посмотреть регламент оборудования", "clarify")
            await self.pause(page, 7)
            await choose(page, "equipment_regulations", "forbidden")
            await self.pause(page, 11)
            await query(page, "Какая завтра погода в Москве?", "unsupported")
        elif name == "retry":
            await login(page, "operator", DEMO)
            await expect(page.locator("#demo-mode")).to_contain_text("DEMO MODE")
            await self.pause(page, 6)
            data = await query(page, "Какой статус заявки ТО-104?", "ok")
            assert data["demo_mode"] is True
            await self.pause(page, 10)
            # Jaeger export is batched. Wait for this exact trace, not for a shell job.
            async with httpx.AsyncClient(trust_env=False) as client:
                for _ in range(20):
                    result = await client.get(f"http://127.0.0.1:16686/api/traces/{data['trace_id']}")
                    if result.is_success and result.json().get("data"):
                        break
                    await asyncio.sleep(.5)
                spans = result.json()["data"][0]["spans"]
            assert sum(s["operationName"] == "execute_handler" for s in spans) == 2
            assert sum(s["operationName"] == "bounded_retry" for s in spans) == 1
            self.evidence.append({"retry_trace_id": data["trace_id"], "attempts": 2})
            await page.goto(f"http://127.0.0.1:16686/trace/{data['trace_id']}")
            await expect(page.get_by_text("bounded_retry", exact=True)).to_be_visible()
        elif name == "metrics":
            await page.goto("http://127.0.0.1:3000/login")
            await page.locator('input[name="user"]').fill("admin")
            await page.locator('input[name="password"]').fill(os.environ["GRAFANA_PASSWORD"])
            await page.get_by_role("button", name="Log in", exact=True).click()
            await page.wait_for_url(lambda url: "/login" not in str(url))
            await page.goto("http://127.0.0.1:3000/d/secure-router")
            await expect(page.get_by_text("Completed RPS (including refusals)", exact=True)).to_be_visible()
            await self.pause(page, 13)
            await self.slide(page, "results")
        self.evidence.append({"scene": name, "status": "PASS"})

    async def run(self):
        make_slides(self.output)
        if self.record:
            make_audio(self.output)
        async with async_playwright() as playwright:
            browser = await playwright.chromium.launch(
                channel="chrome", headless=True, chromium_sandbox=True,
                env={key: os.environ[key] for key in ("PATH", "HOME", "TMPDIR") if key in os.environ},
            )
            try:
                for name, title, duration, _ in CHAPTERS:
                    options = {"viewport": {"width": 1280, "height": 900}, "locale": "ru-RU"}
                    if self.record:
                        options.update(record_video_dir=str(self.output / "raw"),
                                       record_video_size={"width": 1280, "height": 900})
                    context = await browser.new_context(**options)

                    async def local_only(route):
                        host = urlparse(route.request.url).hostname
                        if host and host not in {"127.0.0.1", "localhost"}:
                            await route.abort()
                        else:
                            await route.continue_()

                    await context.route("**/*", local_only)
                    page = await context.new_page()
                    page.set_default_timeout(20000)
                    started = time.monotonic()
                    try:
                        await self.scene(page, name)
                        await page.screenshot(path=str(self.output / f"{name}.png"))
                        if self.record:
                            remaining = duration - (time.monotonic() - started)
                            if remaining < 1:
                                raise ValueError(f"actions_exceed_chapter_{name}")
                            await page.wait_for_timeout(remaining * 1000)
                    finally:
                        await context.close()
                    if self.record:
                        raw = await page.video.path()
                        command([
                            "ffmpeg", "-v", "error", "-n", "-i", raw,
                            "-i", str(self.output / f"{name}.aiff"),
                            "-vf", "fps=25,scale=1280:900,tpad=stop_mode=clone:stop_duration=2",
                            "-af", "apad", "-t", str(duration), "-c:v", "libx264",
                            "-preset", "fast", "-crf", "21", "-pix_fmt", "yuv420p",
                            "-c:a", "aac", "-ar", "48000", "-ac", "2",
                            str(self.output / f"{name}.mp4"),
                        ])
                    print(f"PASS: {name} — {title}", flush=True)
            finally:
                await browser.close()
        (self.output / "checks.json").write_text(json.dumps(self.evidence, indent=2))
        if self.record:
            concat = self.output / "chapters.txt"
            concat.write_text("".join(f"file '{name}.mp4'\n" for name, *_ in CHAPTERS))
            final = self.output / "secure-router-demo.mp4"
            command(["ffmpeg", "-v", "error", "-n", "-f", "concat", "-safe", "0",
                     "-i", str(concat), "-c", "copy", "-movflags", "+faststart", str(final)])
            metadata = probe(final)
            duration = float(metadata["format"]["duration"])
            assert 300 <= duration <= 420
            assert {s["codec_type"] for s in metadata["streams"]} >= {"video", "audio"}
            (self.output / "video-metadata.json").write_text(json.dumps(metadata, indent=2))
            print(f"VIDEO: {final} ({duration:.2f} seconds)", flush=True)


async def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--record", action="store_true")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    async with httpx.AsyncClient(trust_env=False) as client:
        try:
            await client.get(DEMO + "/health/live", timeout=1)
        except httpx.ConnectError:
            pass
        else:
            raise ValueError("demo_port_8001_already_in_use")
    environment = {
        **os.environ, "ENABLE_ROUTER": "1", "ALL_SOURCES": "1", "ENABLE_TELEMETRY": "1",
        "ROUTING_THRESHOLD": "0.87", "ROUTING_MARGIN": "0.035",
        "DEMO_MODE": "1", "DEMO_FAIL_COUNT": "1", "DEMO_FAIL_ROUTE": "ticket_status",
    }
    with (args.output / "demo-server.log").open("w") as log:
        process = subprocess.Popen([
            sys.executable, "-m", "uvicorn", "knowledge_platform.main:app",
            "--host", "127.0.0.1", "--port", "8001", "--no-access-log",
        ], env=environment, stdout=log, stderr=log)
        try:
            async with httpx.AsyncClient(trust_env=False) as client:
                for _ in range(60):
                    try:
                        response = await client.get(DEMO + "/health/live", timeout=1)
                        if response.is_success:
                            break
                    except httpx.ConnectError:
                        pass
                    if process.poll() is not None:
                        raise RuntimeError("demo_server_failed")
                    await asyncio.sleep(.5)
                else:
                    raise TimeoutError("demo_server_not_ready")
            await Recorder(args.output, args.record).run()
        finally:
            process.terminate()
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except Exception as exc:  # noqa: BLE001 - Playwright errors may contain credential fill arguments
        print(f"FAILED: {type(exc).__name__}; no credential-bearing exception details emitted.", file=sys.stderr)
        raise SystemExit(1) from None
