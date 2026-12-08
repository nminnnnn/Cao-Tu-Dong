const {test} = require('node:test');
const assert = require('node:assert/strict');
const vm = require('node:vm');
const fs = require('node:fs');
async function popup({url = 'http://localhost:8080/tasks/7/jobs/63?frame=21', existing, reuse = true} = {}) {
  const elements = new Map();
  function element(id) {
    if (!elements.has(id)) elements.set(id, {style: {}, disabled: true, listeners: {},
      addEventListener(type, listener) {this.listeners[type] = listener;}});
    return elements.get(id);
  }
  const calls = [];
  const chrome = {
    storage: {local: {get: async defaults => ({...defaults, reuse})}, session: {
      get: async () => ({egopropTab: existing ? 42 : undefined}),
      set: async value => calls.push(['stored', value])}},
    tabs: {query: async () => [{id: 1, url}], get: async () => existing,
      create: async value => {calls.push(['created', value]); return {id: 2, windowId: 1};},
      update: async (id, value) => {calls.push(['updated', id, value]); return {id, windowId: 1};}},
    windows: {update: async () => {}}, runtime: {openOptionsPage: async () => calls.push(['options'])}
  };
  const sandbox = vm.createContext({chrome, document: {querySelector: element}, URL, console});
  vm.runInContext(fs.readFileSync('extension/job-link.js', 'utf8'), sandbox);
  vm.runInContext(fs.readFileSync('extension/popup.js', 'utf8'), sandbox);
  await new Promise(resolve => setImmediate(resolve));
  return {element, calls};
}
test('opens current job, preserving trustworthy frame and no token', async () => {
  const result = await popup({url: 'http://localhost:8080/tasks/7/jobs/63?frame=0&token=secret'});
  assert.equal(result.element('#open').disabled, false);
  await result.element('#open').listeners.click();
  const url = new URL(result.calls.find(c => c[0] === 'created')[1].url);
  assert.equal(url.origin, 'http://127.0.0.1:8000');
  assert.equal(url.searchParams.get('frame'), '0');
  assert.equal(url.href.includes('secret'), false);
});
test('reuses only its own tab that is still an EgoProp workspace', async () => {
  const result = await popup({existing: {id: 42, url: 'http://127.0.0.1:8000/open?job=8'}});
  await result.element('#open').listeners.click();
  assert.equal(result.calls.find(c => c[0] === 'updated')[1], 42);
  assert.equal(result.calls.some(c => c[0] === 'created'), false);
});
test('does not navigate a previously owned tab that user moved to another website', async () => {
  const result = await popup({existing: {id: 42, url: 'https://example.com/'}});
  await result.element('#open').listeners.click();
  assert.equal(result.calls.some(c => c[0] === 'updated'), false);
  assert.equal(result.calls.some(c => c[0] === 'created'), true);
});
test('invalid and wrong-origin tabs show explanation and keep launcher disabled', async () => {
  for (const url of ['chrome://newtab', 'http://localhost:8081/tasks/7/jobs/63', 'http://localhost:8080/tasks/7']) {
    const result = await popup({url});
    assert.equal(result.element('#open').disabled, true);
    assert.ok(result.element('#job-info').textContent);
    assert.equal(result.calls.length, 0);
  }
});
test('Manifest V3 uses local host permissions and no content injection or remote code', () => {
  const manifest = JSON.parse(fs.readFileSync('extension/manifest.json'));
  assert.equal(manifest.manifest_version, 3);
  assert.deepEqual(manifest.permissions, ['activeTab', 'storage']);
  assert.ok(manifest.host_permissions.every(p => /:\/\/(localhost|127\.0\.0\.1)\//.test(p)));
  assert.equal(manifest.content_scripts, undefined);
});
