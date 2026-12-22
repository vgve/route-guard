// Run with node --test tests/test_streaming_ui.cjs (no browser dependencies).
const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');

function setup(frames) {
  const makeNode = () => ({
    ownText: '', children: [], hidden: false, open: false,
    get textContent() { return this.ownText + this.children.map((c) => c.textContent).join(''); },
    set textContent(value) { this.ownText = value; this.children = []; },
    replaceChildren(...children) { this.ownText = ''; this.children = children; },
    append(...children) { this.children.push(...children); },
    addEventListener() {},
  });
  const elements = new Map();
  const element = (id) => {
    if (!elements.has(id)) elements.set(id, makeNode());
    return elements.get(id);
  };
  let release;
  const gate = new Promise((resolve) => { release = resolve; });
  const encoder = new TextEncoder();
  const stream = new ReadableStream({
    async start(controller) {
      const first = encoder.encode(frames[0]);
      // Split UTF-8 bytes and SSE delimiters across arbitrary network chunks.
      for (let i = 0; i < first.length; i += 3) controller.enqueue(first.slice(i, i + 3));
      await gate;
      if (frames[1]) controller.enqueue(encoder.encode(frames[1]));
      controller.close();
    },
  });
  const context = vm.createContext({
    document: { getElementById: element, createElement: makeNode }, AbortController, TextDecoder,
    fetch: async (url) => url === '/api/info'
      ? { json: async () => ({}) }
      : { headers: new Headers({ 'Content-Type': 'text/event-stream' }), body: stream },
  });
  vm.runInContext(fs.readFileSync(path.join(__dirname, '../src/knowledge_platform/web/app.js'), 'utf8'), context);
  return { context, element, release };
}
const frame = (event, data) => `event: ${event}\ndata: ${JSON.stringify(data)}\n\n`;
const initial = frame('sources', { status: 'ok', items: [{ text: 'Исходная выдержка' }] })
  + frame('delta', { text: 'Черновик <b>текст</b>' });
const tick = () => new Promise((resolve) => setImmediate(resolve));

for (const outcome of ['ok', 'unavailable', 'insufficient_context', 'disconnect', 'error']) {
  test(`draft lifecycle: ${outcome}`, async () => {
    const final = outcome === 'disconnect' ? '' : outcome === 'error'
      ? frame('error', { status: 'controlled_error' })
      : frame('done', { status: 'ok', items: [{ text: 'Исходная выдержка' }],
        generation: { status: outcome, text: 'Проверенный ответ', citations: [] } });
    const { context, element, release } = setup([initial, final]);
    const result = vm.runInContext('query({query: "test"})', context);
    await tick();
    assert.match(element('draft-status').textContent, /Непроверенный черновик/);
    assert.equal(element('answer').textContent, 'Черновик <b>текст</b>');
    assert.match(element('result').textContent, /Исходная выдержка/);
    assert.match(element('sources').textContent, /Исходная выдержка/);
    assert.equal(element('sources-panel').hidden, false);
    assert.equal(element('technical-details').open, false);
    release();
    await result;
    assert.equal(element('draft-status').textContent, '');
    assert.doesNotMatch(element('answer').textContent, /Черновик/);
    assert.match(element('result').textContent, /Исходная выдержка/);
    assert.match(element('sources').textContent, /Исходная выдержка/);
    assert.equal(element('sources-panel').hidden, false);
    assert.equal(element('technical-details').open, false);
    if (outcome === 'ok') assert.equal(element('answer').textContent, 'Проверенный ответ');
  });
}

test('clearResult prevents late stream events from restoring a draft', async () => {
  const { context, element, release } = setup([initial,
    frame('delta', { text: 'late' }) + frame('done', { status: 'ok' })]);
  const result = vm.runInContext('query({query: "test"})', context);
  await tick();
  vm.runInContext('clearResult()', context);
  release();
  await result;
  assert.equal(element('answer').textContent, '');
  assert.equal(element('result').textContent, '');
  assert.equal(element('draft-status').textContent, '');
  assert.equal(element('sources').textContent, '');
  assert.equal(element('sources-panel').hidden, true);
  assert.equal(element('answer-panel').hidden, true);
});

test('document excerpts and references are plain text; JSON stays collapsed', async () => {
  const item = { title: '<img src=x onerror=alert(1)>', text: '<script>text</script>',
    source: { format: 'pdf', file: 'DOC-001.pdf', page: 1 } };
  const { context, element, release } = setup([frame('sources', { items: [item] }),
    frame('done', { status: 'ok', items: [item], generation: { status: 'unavailable' } })]);
  const result = vm.runInContext('query({query: "test"})', context);
  await tick();
  assert.match(element('sources').textContent, /DOC-001.pdf, стр. 1/);
  assert.match(element('sources').textContent, /<script>text<\/script>/);
  assert.equal(element('sources').children[0].children[0].textContent, item.title);
  release(); await result;
  assert.match(element('answer').textContent, /Проверенный ответ модели недоступен/);
  assert.match(element('sources').textContent, /<script>text<\/script>/);
  assert.equal(element('technical-details').open, false);
});

test('SQL and graph results remain readable without opening JSON', () => {
  const { context, element, release } = setup(['']);
  vm.runInContext(`renderSources([{ id: 'ТО-104', status: 'in_progress', equipment_id: 'X', source: { system: 'postgresql' } }])`, context);
  assert.match(element('sources').textContent, /Заявка ТО-104Статус: В работе/);
  vm.runInContext(`renderSources([{ title: 'Регламент', path: [{id: 'X'}], source: {system: 'neo4j'} }])`, context);
  assert.match(element('sources').textContent, /РегламентСвязан с оборудованием: X/);
  release();
});
