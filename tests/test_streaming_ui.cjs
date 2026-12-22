// Run with node --test tests/test_streaming_ui.cjs (no browser dependencies).
const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');

function setup(frames) {
  const elements = new Map();
  const element = (id) => {
    if (!elements.has(id)) elements.set(id, {
      textContent: '', replaceChildren() {}, addEventListener() {}, append() {},
    });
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
    document: { getElementById: element }, AbortController, TextDecoder,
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

for (const outcome of ['ok', 'unavailable', 'disconnect', 'error']) {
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
    release();
    await result;
    assert.equal(element('draft-status').textContent, '');
    assert.doesNotMatch(element('answer').textContent, /Черновик/);
    assert.match(element('result').textContent, /Исходная выдержка/);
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
});
