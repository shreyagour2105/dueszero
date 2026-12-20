import { test } from 'node:test';
import assert from 'node:assert/strict';
import { waitForAuthReady, ReadinessError } from '../lib/auth-readiness.ts';
const opts = { budgetMs: 200, probeMs: 20, delayMs: 1 };
const ready = () => Response.json({status:'ready'});
test('warm server returns on first probe', async t => {
  const fetch = t.mock.method(globalThis, 'fetch', async () => ready());
  await waitForAuthReady('/ready', new AbortController().signal, () => {}, opts);
  assert.equal(fetch.mock.callCount(), 1);
});
test('sleeping gateway then delayed database then ready', async t => {
  const responses = [new Response('', {status:502}), Response.json({detail:{code:'storage_starting'}},{status:503}), ready()];
  t.mock.method(globalThis, 'fetch', async () => responses.shift());
  const issues = [];
  await waitForAuthReady('/ready', new AbortController().signal, x => issues.push(x), opts);
  assert.deepEqual(issues, ['starting','database']);
});
test('network failure is bounded and classified', async t => {
  t.mock.method(globalThis, 'fetch', async () => { throw new TypeError('offline'); });
  await assert.rejects(waitForAuthReady('/ready', new AbortController().signal, () => {}, {...opts,budgetMs:30}), e => e instanceof ReadinessError && e.issue === 'network');
});
test('cancellation stops polling', async t => {
  const c = new AbortController();
  const fetch = t.mock.method(globalThis, 'fetch', async () => new Response('',{status:502}));
  await assert.rejects(waitForAuthReady('/ready', c.signal, () => c.abort(), opts), {name:'AbortError'});
  assert.equal(fetch.mock.callCount(),1);
});
