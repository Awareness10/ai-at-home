# pool

Runs async tasks with a limit on how many run at once. No dependencies. Run the tests with `npm test`.

    const pool = createPool({ concurrency: 2, retries: 1, retryDelay: 100, timeout: 5000 });
    const result = await pool.run((signal) => fetch(url, { signal }));
    await pool.drain();

- `run(task, { signal })` returns a promise for the task's result. `task` is called with an `AbortSignal`, and may
  be a normal function that returns a value or throws. Tasks start in the order of their `run` calls.
- At most `concurrency` (default 4) tasks run at once. A task that waits for its retry doesn't take up a slot;
  it goes to the back of the queue when `retryDelay` ms (default 0) are over.
- A failed task is tried again up to `retries` (default 0) times. `run` then rejects with the last error.
- `timeout` (ms, default none) applies to each attempt. When it is over, the attempt's signal is aborted and the
  attempt counts as failed with a `TimeoutError` (`error.name`), at once, even if the task ignores its signal.
- Aborting the `signal` given to `run` rejects the promise at once with `signal.reason`, whether the task waits,
  runs or is about to be retried. A waiting task never starts, a running one gets its signal aborted and frees its
  slot, and nothing is retried. The same if the signal was already aborted when `run` was called.
- `drain()` resolves when every task given to `run` so far or while draining has settled, retries included. It
  never rejects. With nothing to do it resolves right away.
- `pool.running` and `pool.waiting`: the number of running tasks, and of tasks in the queue or waiting for a retry.
- No timers or abort listeners stay behind when a task has settled.
