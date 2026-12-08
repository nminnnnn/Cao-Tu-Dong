const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
require('../web/dist/job-link.js');
const {parseJob, localLink, origin} = globalThis.EgoPropLink;
test('website and extension share exactly the same URL contract', () => {
  assert.equal(fs.readFileSync('web/dist/job-link.js', 'utf8'), fs.readFileSync('extension/job-link.js', 'utf8'));
});
test('preserves explicit frame zero, offset frame, and omits unknown frame', () => {
  for (const frame of [0, 21, 142]) {
    const job = parseJob(`http://localhost:8080/tasks/7/jobs/63?frame=${frame}`, 'http://localhost:8080');
    assert.equal(new URL(localLink('http://127.0.0.1:8000', job)).searchParams.get('frame'), String(frame));
  }
  assert.equal(new URL(localLink('http://127.0.0.1:8000', parseJob('http://localhost:8080/tasks/7/jobs/63', 'http://localhost:8080'))).searchParams.has('frame'), false);
});
test('rejects wrong origins, ports, non-jobs, unsafe IDs, and ambiguous frame', () => {
  for (const url of ['http://evil.test/tasks/7/jobs/63', 'http://localhost:8081/tasks/7/jobs/63',
    'http://localhost:8080/tasks/7', 'http://localhost:8080/tasks/0/jobs/63',
    'http://localhost:8080/tasks/7/jobs/9007199254740992',
    'http://localhost:8080/tasks/7/jobs/63?frame=-1',
    'http://localhost:8080/tasks/7/jobs/63?frame=1&frame=2',
    'http://user:password@localhost:8080/tasks/7/jobs/63']) {
    assert.throws(() => parseJob(url, 'http://localhost:8080'), url);
  }
});
test('does not forward query tokens and enforces loopback destination', () => {
  const job = parseJob('http://localhost:8080/tasks/7/jobs/63?token=secret&frame=21', 'http://localhost:8080');
  const url = localLink('http://127.0.0.1:8000', job);
  assert.equal(url.includes('secret'), false);
  assert.throws(() => localLink('http://evil.test', job));
  assert.throws(() => origin('javascript:alert(1)'));
});
