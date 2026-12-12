import assert from 'node:assert/strict';
import { getEventListeners } from 'node:events';
import { test as nodeTest } from 'node:test';
import { setTimeout as sleep } from 'node:timers/promises';

import { createPool } from './src/pool.js';

const test = (name, body) => nodeTest(name, { timeout: 3000 }, body);
const fail = async () => {
  throw new Error('no');
};
const soon = (promise, ms = 200) =>
  Promise.race([promise, sleep(ms, undefined, { ref: false }).then(() => Promise.reject(new Error('still pending')))]);

test('sync throw rejects and frees the slot', async () => {
  const pool = createPool({ concurrency: 1 });
  await assert.rejects(soon(pool.run(() => { throw new Error('sync'); })), /sync/);
  assert.equal(await soon(pool.run(async () => 1)), 1);
  assert.equal(pool.running, 0);
});

test('sync throw is retried', async () => {
  let calls = 0;
  const pool = createPool({ concurrency: 1, retries: 1 });
  assert.equal(await soon(pool.run(() => { if (++calls < 2) throw new Error('sync'); return 7; })), 7);
});

test('plain value works', async () => {
  assert.equal(await soon(createPool().run(() => 5)), 5);
});

test('drain waits for a delayed retry', async () => {
  const pool = createPool({ retries: 2, retryDelay: 20 });
  let calls = 0;
  let settled = false;
  pool.run(async () => { if (++calls < 3) throw new Error('no'); }).then(() => { settled = true; });
  await pool.drain();
  assert.equal(calls, 3);
  await sleep(0);
  assert.ok(settled);
});

test('drain called during the delay waits too', async () => {
  const pool = createPool({ retries: 1, retryDelay: 40 });
  let calls = 0;
  pool.run(async () => { if (++calls < 2) throw new Error('no'); });
  await sleep(15);
  assert.deepEqual([pool.running, pool.waiting], [0, 1]);
  await pool.drain();
  assert.equal(calls, 2);
});

test('drain resolves after failures and when idle', async () => {
  const pool = createPool();
  await soon(pool.drain());
  pool.run(fail).catch(() => {});
  await soon(pool.drain());
});

test('drain includes tasks added while draining', async () => {
  const pool = createPool({ concurrency: 1 });
  let done = false;
  pool.run(() => sleep(10));
  const drained = pool.drain();
  pool.run(async () => { await sleep(20); done = true; });
  await drained;
  assert.ok(done);
});

test('aborted while queued: rejects at once, never runs', async () => {
  const pool = createPool({ concurrency: 1 });
  const control = new AbortController();
  let ran = false;
  const first = pool.run(() => sleep(60));
  const second = pool.run(async () => { ran = true; }, { signal: control.signal });
  const start = performance.now();
  control.abort(new Error('changed my mind'));
  await assert.rejects(second, /changed my mind/);
  assert.ok(performance.now() - start < 30, 'rejected late');
  assert.equal(pool.waiting, 0);
  await first;
  await pool.drain();
  assert.equal(ran, false);
});

test('aborted before run', async () => {
  const pool = createPool();
  let ran = false;
  await assert.rejects(soon(pool.run(async () => { ran = true; }, { signal: AbortSignal.abort(new Error('early')) })), /early/);
  await sleep(5);
  assert.equal(ran, false);
  assert.equal(pool.running + pool.waiting, 0);
  await soon(pool.drain());
});

test('aborted while running: rejects, frees the slot, no retry', async () => {
  const pool = createPool({ concurrency: 1, retries: 3 });
  const control = new AbortController();
  let calls = 0;
  let inner;
  const job = pool.run((signal) => { calls++; inner = signal; return new Promise(() => {}); }, { signal: control.signal });
  await sleep(5);
  control.abort(new Error('stop'));
  await assert.rejects(soon(job), /stop/);
  assert.ok(inner.aborted);
  assert.equal(inner.reason.message, 'stop');
  assert.equal(await soon(pool.run(async () => 'next')), 'next');
  await sleep(20);
  assert.equal(calls, 1);
  assert.equal(pool.running, 0);
});

test('aborted during the retry delay', async () => {
  const pool = createPool({ retries: 1, retryDelay: 50 });
  const control = new AbortController();
  let calls = 0;
  const job = pool.run(async () => { calls++; throw new Error('no'); }, { signal: control.signal });
  await sleep(10);
  control.abort(new Error('stop'));
  await assert.rejects(soon(job, 25), /stop/);
  await soon(pool.drain(), 25);
  assert.equal(pool.waiting, 0);
  await sleep(70);
  assert.equal(calls, 1);
});

test('a retry does not block the slot and goes to the back', async () => {
  const pool = createPool({ concurrency: 1, retries: 1, retryDelay: 5 });
  const order = [];
  let first = true;
  const a = pool.run(async () => { order.push('a'); if (first) { first = false; throw new Error('no'); } });
  const b = pool.run(async () => { order.push('b'); await sleep(20); });
  const c = pool.run(async () => { order.push('c'); });
  await Promise.all([a, b, c]);
  assert.deepEqual(order, ['a', 'b', 'c', 'a']);
});

test('timeout per attempt, then the last error', async () => {
  const pool = createPool({ concurrency: 1, retries: 1, timeout: 15 });
  const signals = [];
  const start = performance.now();
  await assert.rejects(pool.run((signal) => { signals.push(signal); return new Promise(() => {}); }), { name: 'TimeoutError' });
  assert.equal(signals.length, 2);
  assert.ok(signals.every((s) => s.aborted));
  assert.ok(performance.now() - start < 200);
  assert.equal(pool.running, 0);
});

test('an attempt that fails after its timeout does no harm', async () => {
  const pool = createPool({ timeout: 10 });
  const errors = [];
  const listen = (error) => errors.push(error);
  process.on('unhandledRejection', listen);
  await assert.rejects(pool.run(async () => { await sleep(25); throw new Error('late'); }), { name: 'TimeoutError' });
  await sleep(40);
  process.off('unhandledRejection', listen);
  assert.deepEqual(errors, []);
  assert.equal(pool.running, 0);
});

test('no abort listeners stay behind', async () => {
  const pool = createPool({ concurrency: 2, retries: 2 });
  const { signal } = new AbortController();
  for (let i = 0; i < 5; i++) await pool.run(async () => i, { signal });
  await pool.run(fail, { signal }).catch(() => {});
  assert.equal(getEventListeners(signal, 'abort').length, 0);
});

test('starts in order', async () => {
  const pool = createPool({ concurrency: 2 });
  const order = [];
  await Promise.all([0, 1, 2, 3, 4, 5].map((i) => pool.run(async () => { order.push(i); await sleep(3); })));
  assert.deepEqual(order, [0, 1, 2, 3, 4, 5]);
});
