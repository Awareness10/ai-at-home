import assert from 'node:assert/strict';
import { test } from 'node:test';
import { setTimeout as sleep } from 'node:timers/promises';

import { createPool } from '../src/pool.js';

test('runs at most `concurrency` tasks at once', async () => {
  const pool = createPool({ concurrency: 2 });
  let now = 0;
  let most = 0;
  const task = async () => {
    most = Math.max(most, ++now);
    await sleep(5);
    return now--;
  };
  await Promise.all([1, 2, 3, 4, 5].map(() => pool.run(task)));
  assert.equal(most, 2);
});

test('tries again after a failure', async () => {
  const pool = createPool({ retries: 2 });
  let calls = 0;
  const result = await pool.run(async () => {
    if (++calls < 3) throw new Error('no');
    return 'yes';
  });
  assert.equal(result, 'yes');
});

test('times out', async () => {
  const pool = createPool({ timeout: 10 });
  await assert.rejects(pool.run(() => sleep(50)), { name: 'TimeoutError' });
});
